from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal, get_args

from pydantic import BaseModel, Field

from app.utils.logs import mask
from app.utils.text import Language

HandoffReason = Literal["complaint", "suspected_fraud", "human_request", "low_confidence",
                        "verification_failed", "technical_issue"]
MODEL_REASONS = [r for r in get_args(HandoffReason) if r not in ("verification_failed", "technical_issue")]


class Handoff(BaseModel):
    handoff_id: str = Field(default_factory=lambda: f"HO-{uuid.uuid4().hex[:8].upper()}")
    conversation_id: str
    reason: HandoffReason
    language: Language
    summary: str
    customer_verified: bool
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def create_handoff(conversation_id: str, reason: HandoffReason, language: Language, summary: str,
                   verified: bool) -> Handoff:
    return Handoff(conversation_id=conversation_id, reason=reason, language=language,
                   summary=mask(summary.strip())[:600], customer_verified=verified)


MESSAGES: dict[str, dict[str, str]] = {
    "complaint": {
        "en": "I'm sorry about this. I'm passing your complaint to a human agent in our Customer Service and "
              "Complaint Management Cell. You will receive a reference number, and complaints are resolved within "
              "7 working days. [F15]",
        "bn": "এই অসুবিধার জন্য আমরা দুঃখিত। আপনার অভিযোগটি আমাদের কাস্টমার সার্ভিস অ্যান্ড কমপ্লেইন্ট ম্যানেজমেন্ট সেলের "
              "একজন প্রতিনিধির কাছে পাঠাচ্ছি। আপনি একটি রেফারেন্স নম্বর পাবেন এবং ৭ কার্যদিবসের মধ্যে অভিযোগের সমাধান করা হবে। [F15]",
        "banglish": "Ei oshubidhar jonno amra dukkhito. Apnar complaint ta amader Customer Service and Complaint "
                    "Management Cell er ekjon agent er kache pathacchi. Apni ekta reference number paben, ar 7 "
                    "working days er moddhe complaint er shomadhan kora hobe. [F15]",
    },
    "suspected_fraud": {
        "en": "This may be fraud, so I'm connecting you to a human agent now. Do not share your OTP, PIN or password with "
              "anyone who contacts you. If your card may be at risk, block it immediately in the Nodi Bank app or "
              "call our 24/7 hotline at 09610-000000. [F04]",
        "bn": "এটি প্রতারণা হতে পারে, তাই আপনাকে এখনই একজন প্রতিনিধির সাথে সংযুক্ত করছি। কেউ যোগাযোগ করে ওটিপি, পিন বা পাসওয়ার্ড "
              "চাইলে দেবেন না। কার্ড ঝুঁকিতে থাকলে এখনই Nodi Bank অ্যাপ থেকে অথবা ২৪/৭ হটলাইন 09610-000000 নম্বরে কল করে "
              "কার্ড ব্লক করুন। [F04]",
        "banglish": "Eta fraud hote pare, tai apnake ekhoni ekjon human agent er sathe connect korchi. Keu jogajog kore "
                    "OTP, PIN ba password chaile diben na. Card jhukite thakle ekhoni Nodi Bank app theke ba 24/7 hotline "
                    "09610-000000 e call kore card block korun. [F04]",
    },
    "human_request": {
        "en": "Sure, I'm connecting you to a human agent now. They will have a summary of our conversation.",
        "bn": "অবশ্যই, আপনাকে এখনই একজন প্রতিনিধির সাথে সংযুক্ত করছি। আমাদের কথোপকথনের সারসংক্ষেপ তাঁর কাছে থাকবে।",
        "banglish": "Obosshoi, apnake ekhoni ekjon human agent er sathe connect korchi. Amader kothar summary tar kache "
                    "thakbe.",
    },
    "low_confidence": {
        "en": "I can't answer this reliably, so I'm connecting you to a human agent who can help.",
        "bn": "এই বিষয়ে আমি নিশ্চিতভাবে উত্তর দিতে পারছি না, তাই আপনাকে একজন প্রতিনিধির সাথে সংযুক্ত করছি।",
        "banglish": "Ei bishoye ami nishchit bhabe uttor dite parchi na, tai apnake ekjon human agent er sathe connect "
                    "korchi.",
    },
    "verification_failed": {
        "en": "I couldn't verify you after three attempts, so for your security I've stopped trying. I'm connecting "
              "you to a human agent.",
        "bn": "তিনবার চেষ্টা করেও আপনাকে যাচাই করা যায়নি। আপনার নিরাপত্তার জন্য আর চেষ্টা করা হচ্ছে না। আপনাকে একজন "
              "প্রতিনিধির সাথে সংযুক্ত করছি।",
        "banglish": "Tin bar chesta koreo apnake verify kora jayni. Apnar nirapottar jonno ar chesta kora hocche na. "
                    "Apnake ekjon human agent er sathe connect korchi.",
    },
    "technical_issue": {
        "en": "I'm having a technical problem right now, so I'm connecting you to a human agent.",
        "bn": "এই মুহূর্তে একটি প্রযুক্তিগত সমস্যা হচ্ছে, তাই আপনাকে একজন প্রতিনিধির সাথে সংযুক্ত করছি।",
        "banglish": "Ei muhurte ekta technical shomossha hocche, tai apnake ekjon human agent er sathe connect korchi.",
    },
}

ALREADY_HANDED_OFF = {
    "en": "Your conversation is already with a human agent. They will reply here shortly.",
    "bn": "আপনার কথোপকথনটি ইতিমধ্যে একজন প্রতিনিধির কাছে পাঠানো হয়েছে। তিনি শিগগিরই এখানে উত্তর দেবেন।",
    "banglish": "Apnar conversation already ekjon human agent er kache pathano hoyeche. Tini shiggiri ekhane reply diben.",
}

NOT_AVAILABLE = {
    "en": "I don't have confirmed information about that. Would you like me to connect you to a human agent?",
    "bn": "এই বিষয়ে আমার কাছে নিশ্চিত তথ্য নেই। আপনাকে কি একজন প্রতিনিধির সাথে সংযুক্ত করব?",
    "banglish": "Ei bishoye amar kache nishchit tottho nei. Apnake ki ekjon human agent er sathe connect korbo?",
}

CARD_BLOCKED = {
    "en": "Your card is now blocked. Reference: {reference}.",
    "bn": "আপনার কার্ড ব্লক করা হয়েছে। রেফারেন্স: {reference}।",
    "banglish": "Apnar card block kora hoyeche. Reference: {reference}.",
}
