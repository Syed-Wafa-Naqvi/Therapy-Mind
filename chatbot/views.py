from __future__ import annotations
import os
import re
from datetime import datetime
from django.utils import timezone
from typing import List, Dict
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from accounts.models import UserProfile, UserWellnessTest
from subscriptions.models import UserSubscription
from .models import TherapySession, ChatMessage


EMERGENCY_KEYWORDS = [
    r"suicid(e|al)", r"kill myself", r"harm myself", r"end my life", r"can't go on",
]


def _detect_emergency(text: str) -> bool:
    lower = text.lower()
    return any(re.search(pattern, lower) for pattern in EMERGENCY_KEYWORDS)


@login_required
def chat_page(request: HttpRequest) -> HttpResponse:
    session = TherapySession.objects.filter(user=request.user, end_time__isnull=True).order_by("-start_time").first()
    if not session:
        # Enforce sessions remaining for subscribed users
        sub = UserSubscription.objects.filter(user=request.user, active=True).first()
        if sub and getattr(sub, "sessions_remaining", None) is not None and sub.sessions_remaining <= 0:
            return render(request, "chatbot/chat.html", {"session": None, "messages": [], "error": "No sessions remaining on your plan. Please upgrade or wait for reset."})
        session = TherapySession.objects.create(user=request.user, session_type="chat")
        if sub and getattr(sub, "sessions_remaining", None) is not None and sub.sessions_remaining > 0:
            sub.sessions_remaining -= 1
            sub.save(update_fields=["sessions_remaining"])
    messages = ChatMessage.objects.filter(session=session).order_by("timestamp")
    return render(request, "chatbot/chat.html", {"session": session, "messages": messages})


@login_required
def send_message(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "POST required"}, status=405)

    text = request.POST.get("text", "").strip()
    if not text:
        return JsonResponse({"ok": False, "error": "Empty message"}, status=400)

    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    session = TherapySession.objects.filter(user=request.user, end_time__isnull=True).order_by("-start_time").first()
    if not session:
        session = TherapySession.objects.create(user=request.user, session_type="chat")

    # Daily prompt reset and limit check
    profile.reset_prompts_if_needed()
    if profile.prompts_left_today <= 0:
        bot_text = "Amm alright before we continue further, your daily prompt limit has been reached. Upgrading your plan will give you more prompts to keep our conversations going. Would you like to see the available plans? if yes please check it over dashboard."
        ChatMessage.objects.create(session=session, sender="Therapy Mind", text=bot_text)
        return JsonResponse({"ok": True, "bot": bot_text})

    # Save user message
    ChatMessage.objects.create(session=session, sender="user", text=text)

    # Emergency detection
    if _detect_emergency(text):
        session.emergency_flag = True
        session.end_time = timezone.now()
        session.summary = (
            "Emergency detected. If you are in immediate danger, please call 911 or your local emergency number."
        )
        session.save()
        bot_text = (
            "I'm really concerned about what you just shared. If you are in immediate danger, please call 911 or your local emergency number right now. Your safety is the most important thing."
        )
        ChatMessage.objects.create(session=session, sender="Therapy Mind", text=bot_text)
        return JsonResponse({"ok": True, "bot": bot_text, "emergency": True})

    # Get message count for this session
    user_message_count = ChatMessage.objects.filter(session=session, sender="user").count()

    # Free tier: limit number of messages per session (5 prompts)
    if not profile.subscription:
        if user_message_count > 5:
            bot_text = "Our free session time is coming to an end. To continue our conversation and get the support you deserve, please consider choosing one of our plans. I'm here to help you through this."
            ChatMessage.objects.create(session=session, sender="Therapy Mind", text=bot_text)
            return JsonResponse({"ok": True, "bot": bot_text})

    # Generate contextual response
    name = request.user.first_name or request.user.username or "friend"
    lang = profile.language_pref or os.getenv("DEFAULT_LANGUAGE", "en")

    # Get conversation history for context
    history = list(ChatMessage.objects.filter(session=session).order_by("timestamp").values_list("sender", "text"))

    # Get wellness test data if available
    wellness_data = None
    try:
        wellness_test = UserWellnessTest.objects.get(user=request.user)
        wellness_data = {
            'score': wellness_test.get_wellness_score(),
            'concerns': wellness_test.get_key_concerns(),
            'test': wellness_test
        }
    except UserWellnessTest.DoesNotExist:
        pass

    # Generate response with full context
    bot_text = _call_openai_with_context(name, text, lang, history, user_message_count, wellness_data) or _generate_contextual_reply(name, text, lang, history, user_message_count, wellness_data)

    # Store bot message
    ChatMessage.objects.create(session=session, sender="Therapy Mind", text=bot_text)

    # Decrement prompts for all users
    if profile.prompts_left_today > 0:
        profile.prompts_left_today -= 1
        profile.save(update_fields=["prompts_left_today"])

    return JsonResponse({"ok": True, "bot": bot_text})


# Context-aware conversation system with session flow

def _generate_contextual_reply(name: str, user_text: str, lang: str, history: list, message_count: int, wellness_data: dict | None = None) -> str:
    """
    Generates responses following the therapy session flow:
    - First message: Greeting + How are you feeling?
    - Early messages: 2 consoling lines + 1 question to gather info
    - Later messages: Continue empathy + deeper questions
    - Near end: Prepare for summary
    """
    import random

    text_lower = user_text.lower()

    # Urdu support
    if lang == "ur":
        return "میں سمجھ رہا ہوں۔ یہ مشکل وقت ہے لیکن آپ اکیلے نہیں ہیں۔ آپ مجھے اور بتا سکتے ہیں؟"

    # FIRST MESSAGE - Greeting with name (context-aware based on wellness test)
    if message_count == 1:
        if wellness_data and wellness_data.get('concerns'):
            concerns = wellness_data['concerns']
            score = wellness_data['score']

            # Personalized greeting based on wellness test
            if score < 50:
                greeting = f"Hello {name}, welcome. I can see from your wellness assessment that you've been facing some challenges. I'm here to support you through this. How are you feeling right now?"
            elif score < 70:
                greeting = f"Hi {name}, thank you for reaching out. I've reviewed your wellness assessment, and I want you to know this is a safe space for you. What's been on your mind lately?"
            else:
                greeting = f"Welcome {name}. It's great that you're taking proactive steps for your mental health. I'm here to support you. What brings you here today?"

            # Add specific concern acknowledgment
            if 'anxiety' in concerns:
                greeting = f"Hello {name}, I understand you've been experiencing some anxiety. That takes courage to acknowledge. I'm here to help you work through it. How are you feeling right now?"
            elif 'loneliness' in concerns:
                greeting = f"Hi {name}, welcome. I see that feelings of loneliness have been affecting you. You're not alone in this - I'm here with you. What's been on your mind lately?"
            elif 'sleep_issues' in concerns:
                greeting = f"Hello {name}, I understand sleep has been difficult for you lately. That can make everything feel harder. Let's talk about what's been going on. How are you feeling today?"
            elif 'low_motivation' in concerns or 'lack_of_purpose' in concerns:
                greeting = f"Welcome {name}. I know it can feel challenging when motivation feels low. You've taken an important step by being here. What would you like to talk about today?"

            return greeting
        else:
            # No wellness test - standard greeting
            return random.choice([
                f"Hello {name}, welcome. I'm really glad you're here today. How are you feeling right now?",
                f"Hi {name}, thank you for reaching out. This is a safe space for you. How has your day been so far?",
                f"Welcome {name}. I appreciate you taking this step. Tell me, what's on your mind today?"
            ])

    # SECOND MESSAGE - After they share how they feel
    if message_count == 2:
        return random.choice([
            f"I really appreciate you sharing that with me. It takes courage to open up. What's been the main thing that's been bothering you lately?",
            f"Thank you for being honest about how you're feeling. That's an important first step. What brought you here today - what's the biggest challenge you're facing?",
            f"I'm listening, and I want you to know your feelings are completely valid. Can you tell me what specific situation has been weighing on you?"
        ])

    # Build context from conversation
    conversation_text = " ".join([text for sender, text in history if sender == "user"]).lower()

    # Detect main issue from full conversation
    main_issue = None
    if any(word in conversation_text for word in ["breakup", "broke up", "relationship ended", "ex", "dumped"]):
        main_issue = "breakup"
    elif any(word in conversation_text for word in ["anxiety", "anxious", "panic", "worried", "nervous"]):
        main_issue = "anxiety"
    elif any(word in conversation_text for word in ["depressed", "sad", "lonely", "hopeless", "empty"]):
        main_issue = "depression"
    elif any(word in conversation_text for word in ["work", "job", "boss", "colleague", "career"]):
        main_issue = "work_stress"
    elif any(word in conversation_text for word in ["family", "parents", "mom", "dad", "sibling"]):
        main_issue = "family"

    # EARLY CONVERSATION (Messages 3-10): Deep exploration
    if message_count <= 10:
        if main_issue == "breakup":
            return _handle_breakup_conversation(text_lower, conversation_text, message_count)
        elif main_issue == "anxiety":
            return _handle_anxiety_conversation(text_lower, conversation_text, message_count)
        elif main_issue == "depression":
            return _handle_depression_conversation(text_lower, conversation_text, message_count)
        elif main_issue == "work_stress":
            return _handle_work_conversation(text_lower, conversation_text, message_count)
        elif main_issue == "family":
            return _handle_family_conversation(text_lower, conversation_text, message_count)
        else:
            return _handle_general_conversation(text_lower, conversation_text, message_count)

    # LATER CONVERSATION (Messages 11-20): Action planning
    elif message_count <= 20:
        return random.choice([
            f"You're doing really well in expressing all of this. It's clear you're trying hard to work through these feelings. What do you think would be a small first step you could take this week?",
            f"I can see you're processing a lot right now, and that's healthy. Based on everything you've shared, what's one thing you'd like to be different in your life?",
            f"You've shared so much today, and I want to acknowledge your strength in doing that. What kind of support do you think would help you most right now?",
            f"This has been a really honest conversation. I'm wondering - when you imagine feeling better about this, what does that look like for you?",
            f"You're being very reflective, which shows real self-awareness. What's one small change you think might help you cope better day-to-day?"
        ])

    # APPROACHING END (Messages 21+): Preparation for summary
    else:
        return random.choice([
            f"We've covered a lot of important ground today. I want to make sure we wrap up in a way that's helpful for you. How are you feeling compared to when we started?",
            f"You've been very open today, which is wonderful. As we start to close our session, what's been the most helpful thing for you to realize or talk about?",
            f"I think we're coming toward the end of our time together for today. What's one key thing you're taking away from our conversation?",
            f"This has been a meaningful session. Before we wrap up, is there anything else important you want to make sure we've addressed?"
        ])


# Specialized conversation handlers for different issues

def _handle_breakup_conversation(text_lower: str, full_context: str, msg_count: int) -> str:
    import random

    # Check what we already know
    knows_duration = any(word in full_context for word in ["month", "week", "day", "year", "ago", "recent"])
    knows_details = any(word in full_context for word in ["cheated", "fight", "distance", "someone else", "because"])
    knows_feelings = any(word in full_context for word in ["hurt", "angry", "sad", "betrayed", "numb", "lost"])

    # Message 3-4: Duration and initial details
    if msg_count <= 4 and not knows_duration:
        return random.choice([
            "Breakups are incredibly painful, and what you're feeling is completely normal. It's okay to hurt. How long ago did this happen?",
            "I'm sorry you're going through this. Heartbreak is one of the hardest things to process. When did the relationship end?",
            "That must be so difficult. Your pain is real and valid. Can you tell me how recent this breakup is?"
        ])

    # Message 5-7: What happened
    if msg_count <= 7 and not knows_details:
        return random.choice([
            "Thank you for sharing that timeline with me. Every breakup has its own story. What led to the relationship ending - what happened?",
            "I understand. That's still very fresh. If you're comfortable sharing, what were the circumstances around the breakup?",
            "That gives me context. Knowing what happened can help us process it together. Can you walk me through what led to this?"
        ])

    # Message 8-12: Feelings and impact
    if msg_count <= 12:
        if not knows_feelings:
            return random.choice([
                "That must have been really hard to go through. How are you feeling about it all right now - what emotions come up most?",
                "I can imagine how painful that was. When you think about the breakup, what feeling hits you the strongest?",
                "That's a lot to process. Beyond the sadness, what other emotions are you experiencing?"
            ])
        else:
            return random.choice([
                "Those feelings you're describing are all part of the healing process, even though they're painful. How has this been affecting your daily life - your sleep, appetite, or energy?",
                "It's healthy that you're acknowledging these emotions instead of pushing them down. Have you been able to talk to anyone else about this?",
                "What you're feeling makes complete sense given what you've been through. Are there specific times of day when it feels hardest?"
            ])

    # Message 13+: Coping and moving forward
    return random.choice([
        "You're being very brave in facing these feelings. Healing isn't linear, and that's okay. What have you been doing to take care of yourself through this?",
        "I can hear how much this person meant to you. Have you had any contact with them since the breakup?",
        "You're processing this in a really healthy way by talking about it. What do you think you need most right now to help you through this?",
        "Part of healing is remembering who you were before the relationship. What activities or interests did you used to enjoy that you might reconnect with?"
    ])


def _handle_anxiety_conversation(text_lower: str, full_context: str, msg_count: int) -> str:
    import random

    if msg_count <= 6:
        return random.choice([
            "Anxiety can feel overwhelming, but you're not alone in this. It's actually very common. When did you first notice these anxious feelings starting?",
            "I hear you. Anxiety often shows up in both our minds and our bodies. Do you notice any physical symptoms when you feel anxious - like rapid heartbeat, sweating, or tension?",
            "That sounds really difficult to manage. Can you help me understand - is this a general feeling of anxiety, or does it connect to specific situations or triggers?"
        ])
    else:
        return random.choice([
            "You're describing something many people struggle with. What usually helps you feel calmer, even if just temporarily?",
            "Those triggers you mentioned make a lot of sense. Have you noticed any patterns in when the anxiety tends to be worse?",
            "Managing anxiety is about finding what works for you. What coping strategies have you tried, and how effective have they been?"
        ])


def _handle_depression_conversation(text_lower: str, full_context: str, msg_count: int) -> str:
    import random

    if msg_count <= 6:
        return random.choice([
            "I'm really sorry you're feeling this way. Depression can make everything feel heavier. How long have you been experiencing these feelings?",
            "What you're describing sounds really hard. Depression affects everyone differently. Are you still able to do daily tasks, or has that become difficult too?",
            "Thank you for trusting me with this. It takes courage to admit when we're struggling. Have you talked to anyone else about how you've been feeling?"
        ])
    else:
        return random.choice([
            "You're taking an important step by being here. What does a typical day look like for you right now?",
            "Those feelings of emptiness are part of depression, but they don't define who you are. What used to bring you joy before you felt this way?",
            "Depression can make us feel very isolated. Do you have support from friends or family, or do you feel quite alone in this?"
        ])


def _handle_work_conversation(text_lower: str, full_context: str, msg_count: int) -> str:
    import random

    return random.choice([
        "Work stress can really impact our whole lives. It sounds like this has been building up. Is it one specific situation, or more of an ongoing environment issue?",
        "I understand. Work takes up so much of our time, so when it's stressful, it affects everything. How long have you been feeling this way about your job?",
        "That sounds really frustrating to deal with every day. Are you able to leave work at work, or does the stress follow you home?",
        "Workplace dynamics can be so complex. Do you feel like you have any support or allies at work, or are you dealing with this alone?"
    ])


def _handle_family_conversation(text_lower: str, full_context: str, msg_count: int) -> str:
    import random

    return random.choice([
        "Family relationships can be some of the most complicated. What you're feeling about this is completely valid. Can you tell me more about what's been happening?",
        "I hear that this is causing you pain. Family issues run deep because of our history together. What would you most want to change about this situation?",
        "That sounds really difficult. Do you feel like you're able to communicate openly with your family, or does it feel like you're not being heard?",
        "Family dynamics have such a strong impact on us. How has this been affecting your mental health and daily life?"
    ])


def _handle_general_conversation(text_lower: str, full_context: str, msg_count: int) -> str:
    import random

    return random.choice([
        "I'm listening, and I want to understand better. Can you tell me more about what's been on your mind?",
        "That sounds like it's been weighing on you. How long have you been thinking about this?",
        "I appreciate you sharing that. What would you most like help with regarding this situation?",
        "That makes sense. How has this been affecting your mood and daily life?",
        "I understand. What do you think would need to happen for you to feel better about this?",
        "Thank you for trusting me with this. Can you help me understand what feels most difficult about it?",
        "That's important information. How do you usually cope when you're feeling this way?"
    ])


# Old fallback function - keeping for backward compatibility
def _fallback_empathetic_reply(name: str, user_text: str, lang: str) -> str:
    import random

    text_lower = user_text.lower()

    # Urdu support
    if lang == "ur":
        return f"سمجھ گیا۔ آپ کے جذبات بالکل درست ہیں۔ کیا آپ مجھے اس کے بارے میں تھوڑا اور بتا سکتے ہیں؟"

    # FIRST MESSAGE - Greeting/Opening
    if any(word in text_lower for word in ["hello", "hi", "hey", "start", "begin"]):
        return random.choice([
            "Welcome! I'm here to listen. What's been on your mind lately?",
            "Thanks for reaching out today. What would you like to talk about?",
            "I'm glad you're here. What's bringing you in today?"
        ])

    # ANXIETY/STRESS responses - natural flow
    elif any(word in text_lower for word in ["stress", "anxious", "anxiety", "worried", "nervous", "panic"]):
        return random.choice([
            "That sounds really overwhelming. Anxiety often shows up when we're carrying a lot. Is this something that's been building up over time, or did something specific happen recently?",
            "I hear you. Those anxious feelings can be exhausting. Have you noticed any patterns in when these feelings tend to come up?",
            "It makes sense that you're feeling this way. When you're in those anxious moments, what usually goes through your mind?",
            "Stress has a way of affecting everything. How has this been impacting your daily routine or sleep?",
            "That must be really difficult to manage. Do you find yourself worrying about specific things, or is it more of a general unease?"
        ])

    # SADNESS/DEPRESSION responses
    elif any(word in text_lower for word in ["sad", "depressed", "down", "unhappy", "lonely", "hopeless", "empty"]):
        return random.choice([
            "I'm really sorry you're going through this. Feeling this way takes a lot of energy. How long have you been feeling like this?",
            "That sounds incredibly hard. When you're feeling down, do you prefer to be alone or around others?",
            "Those feelings are valid, and I'm glad you're talking about them. Have you noticed anything that makes the sadness a little more bearable, even temporarily?",
            "It's brave of you to share this. Do you remember when you first started noticing these feelings?",
            "That heaviness you're describing - does it feel constant, or are there moments when it lifts a bit?"
        ])

    # ANGER/FRUSTRATION responses
    elif any(word in text_lower for word in ["angry", "frustrated", "upset", "mad", "irritated", "annoyed"]):
        return random.choice([
            "Anger is telling you that something matters to you. What do you think is really at the heart of this frustration?",
            "That sounds really frustrating. When you feel this anger building, what do you usually do?",
            "I can hear how upset you are, and that's completely understandable. Has this been building for a while?",
            "It makes sense to feel angry about that. Do you feel like you've been able to express how you really feel?",
            "Frustration often comes from feeling stuck or unheard. What would need to change for you to feel differently about this?"
        ])

    # WORK-RELATED responses
    elif any(word in text_lower for word in ["work", "job", "career", "boss", "colleague", "office", "meeting", "deadline", "project"]):
        return random.choice([
            "Work stress can really take over your life. Is it a specific situation at work, or more about the overall environment?",
            "That sounds challenging. How is this affecting you outside of work hours?",
            "I understand. Workplace dynamics can be complex. Do you feel like you have support from anyone at work?",
            "That must be exhausting to deal with every day. What keeps you going back, despite the difficulty?",
            "Work-life balance is so important. Are you able to disconnect when you're not at work, or does it follow you home?"
        ])

    # RELATIONSHIP responses
    elif any(word in text_lower for word in ["relationship", "partner", "spouse", "boyfriend", "girlfriend", "marriage", "family", "parents", "mom", "dad"]):
        return random.choice([
            "Relationships can bring up so many emotions. What's been the hardest part for you lately?",
            "That sounds complicated. How do you feel when you're actually with this person?",
            "It's clear this matters a lot to you. Have you been able to talk to them about how you're feeling?",
            "These dynamics can be really tough. What would your ideal situation look like?",
            "I can hear the conflict in that. Do you feel heard and understood in this relationship?"
        ])

    # SLEEP issues
    elif any(word in text_lower for word in ["sleep", "insomnia", "tired", "exhausted", "can't sleep", "awake"]):
        return random.choice([
            "Sleep issues can make everything else harder. How long has this been going on?",
            "That must be exhausting. What's usually going through your mind when you can't sleep?",
            "Not getting enough rest affects everything. Have you noticed what might be keeping you up?",
            "Sleep is so important for mental health. What does your bedtime routine look like?"
        ])

    # POSITIVE mentions - validate but dig deeper
    elif any(word in text_lower for word in ["better", "good", "okay", "fine", "improving", "happy"]):
        return random.choice([
            "That's great to hear. What do you think has been helping?",
            "I'm glad things are feeling a bit better. What changed?",
            "That's progress! What are you doing differently?",
            "It's good that you're noticing improvements. What else would help you maintain this?"
        ])

    # HELP/ADVICE seeking
    elif any(word in text_lower for word in ["help", "what should i", "advice", "how do i", "what can i do"]):
        return random.choice([
            "Let's work through this together. First, tell me a bit more about the situation so I can understand better.",
            "I'd like to help you figure this out. What have you already tried?",
            "That's a good question. Before we explore options, can you tell me more about what's making this difficult?",
            "There are usually a few paths forward. What feels most important to address first?"
        ])

    # GENERAL/FOLLOW-UP responses - natural therapist reactions
    else:
        return random.choice([
            "I see. That must be affecting you quite a bit. Can you walk me through what a typical day looks like for you right now?",
            "Tell me more about that. What goes through your mind when this happens?",
            "That's important to understand. How long has this been something you've been dealing with?",
            "I'm listening. What's the hardest part about this for you?",
            "That makes sense. How do you usually cope when things feel this way?",
            "I understand. When did you first start noticing this?",
            "That sounds significant. How has this been affecting other areas of your life?",
            "I hear you. What do you think would help most right now?",
            "That's a lot to carry. Do you have support from anyone in your life about this?",
            "Thank you for sharing that. What would you like to be different?",
            "I can see why that would be difficult. What's your biggest concern about this situation?",
            "That resonates. Have you noticed any patterns or triggers around this?"
        ])


def _call_openai_with_context(name: str, user_text: str, lang: str, history: list, message_count: int, wellness_data: dict | None = None) -> str | None:
    """Call OpenAI with full conversation context and therapy guidelines"""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("WARNING: OPENAI_API_KEY not set, using contextual fallback responses")
        return None

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        # Build wellness context string
        wellness_context = ""
        if wellness_data:
            score = wellness_data.get('score', 0)
            concerns = wellness_data.get('concerns', [])
            if concerns:
                concerns_text = ", ".join(concerns).replace("_", " ")
                wellness_context = f"\n\nIMPORTANT USER BACKGROUND:\n- Wellness Score: {score}/100\n- Key Areas of Concern: {concerns_text}\n- Use this information naturally in your responses, don't mention the score directly but be aware of their challenges"

        # Build conversation history
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": f"""You are an empathetic, professional therapist having a session with {name}.

CRITICAL RULES:
1. Never say "Hi {name}" or use their name repeatedly - you've already greeted them
2. Every response must be exactly 2-3 sentences maximum
3. First 1-2 sentences: Empathetic, consoling response to what they just said
4. Last sentence: Always end with ONE relevant question to gather more information
5. Ask questions that naturally build on the conversation - NEVER repeat questions they've already answered
6. Detect the main issue (breakup, anxiety, depression, work stress, family issues) and ask progressively deeper questions
7. Sound like a real human therapist - warm, professional, understanding
8. Never say you're an AI, never be robotic
9. For message count {message_count}, adjust your approach:
   - Messages 1-2: Welcome and identify the main problem
   - Messages 3-10: Deep exploration with empathy + specific questions
   - Messages 11-20: Action planning and coping strategies
   - Messages 21+: Prepare for session summary{wellness_context}

Language: {lang}
Current message count: {message_count}
Be natural, empathetic, and ask ONE good question at the end."""}
        ]

        # Add conversation history
        for sender, text in history[-6:]:  # Last 6 messages for context
            role = "user" if sender == "user" else "assistant"
            messages.append({"role": role, "content": text})

        # Get response
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.7,
            max_tokens=150  # Keep responses concise
        )
        return (resp.choices[0].message.content or "").strip()

    except Exception as e:
        print(f"ERROR calling OpenAI: {str(e)}")
        return None


def _call_openai(messages: List[Dict[str, str]]) -> str | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("WARNING: OPENAI_API_KEY not set, using fallback responses")
        return None
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.7,
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        print(f"ERROR calling OpenAI: {str(e)}")
        return None


@login_required
def end_session(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "POST required"}, status=405)
    session = TherapySession.objects.filter(user=request.user, end_time__isnull=True).order_by("-start_time").first()
    if not session:
        return JsonResponse({"ok": False, "error": "No active session"}, status=400)
    # Build summary prompt from last 20 messages
    msgs = ChatMessage.objects.filter(session=session).order_by("timestamp").values_list("sender", "text")
    history = list(msgs)[-20:]
    summary_prompt = (
        "Summarize this short therapy conversation in 5-7 sentences (empathetic tone), then provide exactly three concise, practical tasks for the user before next session, and a warm goodbye. Conversation messages follow as 'user:' or 'assistant:'.\n\n"
        + "\n".join(f"{s}: {t}" for s, t in history)
    )
    content = _call_openai([
        {"role": "system", "content": "You are an empathetic therapist assistant. Keep it brief and kind."},
        {"role": "user", "content": summary_prompt},
    ])
    if not content:
        content = (
            "Today you shared what has been most difficult, and we explored small steps to cope. "
            "Before next time: 1) note one feeling per day, 2) take a 10-minute walk, 3) text a trusted person once. "
            "Thank you for opening up today — take gentle care of yourself."
        )
    session.summary = content
    session.end_time = timezone.now()
    session.save(update_fields=["summary", "end_time"])
    ChatMessage.objects.create(session=session, sender="Therapy Mind", text=content)
    return JsonResponse({"ok": True, "summary": content})
