"""
Few-shot Hinglish message examples organized by trigger type.
These go directly into the LLM prompt to calibrate tone, structure, and language mix.
Each example demonstrates: name + data hook + loss/persuasion frame + single CTA.
"""
from typing import Dict, List

EXAMPLES: Dict[str, List[str]] = {

    "visibility_nudge": [
        "Rajesh bhai, aapka visibility score 42 hai jabki area average 71 hai! 😮 "
        "Ek photo update se 30% visibility badh sakti hai. Abhi karo → dashboard mein Photos section.",

        "Priya ji, aapki salon aaj 5 nearby searches mein nahi aayi. "
        "Profile complete karo aur top pe aao — sirf 2 min lagenge.",

        "Amit bhai, kal 18 log aapke paas ke restaurants search kiye lekin aapko nahi dekha. "
        "Menu photos add karo, visibility turant badhegi!",

        "Sunita ji, aapka listing score 38 hai — area mein sabse low. "
        "Sirf opening hours update karo, score 55+ ho jayega aaj.",
    ],

    "profile_completion": [
        "Vikram bhai, profile 55% complete hai. "
        "Sirf 3 cheezein missing: photos, timing, aur description. 5 minute ka kaam, 2x visibility ka result!",

        "Deepak ji, aapke competitor ka profile 100% complete hai aur uska traffic 3x zyada hai. "
        "Aapka sirf 60% — gap close karo!",

        "Meera ji, 3 photos aur ek offer add karo — profile 60% se 90% ho jayega. "
        "Customers photos dekh ke decide karte hain, reviews se pehle.",

        "Rahul bhai, aapki dukaan ka description missing hai. "
        "50 words likhne se search ranking mein 40% improvement hoti hai — abhi try karo?",
    ],

    "re_engagement": [
        "Ravi bhai, 10 din ho gaye magicpin pe nahi aaye! "
        "Iss beech 34 log aapko search kiye. Wapas aao, customers wait kar rahe hain 💪",

        "Sunita ji, aapki boutique ki listing active nahi dikh rahi. "
        "Ek baar login karke hours update karo — 5 competitors ne already kar liya.",

        "Bhai bahut din ho gaye! Aapke area mein festive season ka traffic 40% badha hai, "
        "lekin aapki listing purani pad rahi hai. Refresh karo?",

        "Anita ji, 12 din se inactive ho. Aapke area mein 3 nayi salons open hui hain. "
        "Ek offer dal ke wapas competition mein aa jao — 5 min ka kaam!",
    ],

    "rating_recovery": [
        "Manoj bhai, 3.8 rating thoda kam hai. "
        "Top trick: last 3 reviews ka reply karo — studies show rating 0.3 points improve hota hai. Try karo?",

        "Neha ji, 2 negative reviews aaye hain is hafte. "
        "Professional reply se customers ka perception change hota hai. Main help kar sakti hoon — boliye?",

        "Suresh bhai, rating 3.2 hai aur area average 4.1 hai. "
        "Ek simple reply — 'Sorry for the inconvenience, please visit again' — bhi bahut kaam karta hai.",

        "Kavita ji, aapke 4 reviews ka koi reply nahi hai. "
        "Merchants jo reply karte hain unka repeat customer rate 35% zyada hota hai. Abhi 2 reply karo?",
    ],

    "search_miss_alert": [
        "Amit bhai, URGENT: kal 23 log 'best restaurant near me' search kiye aapke 500m mein, "
        "lekin aapko nahi dekha! Profile update = instant fix. Karo abhi?",

        "Sunita ji, aaj subah 8 log 'salon near me' search kiya aapke area mein. "
        "Aapki listing nahi dikhi kyunki photos missing hain. 3 photos add karo!",

        "Bhai, kal 31 customers aapki category mein search kiye — aap list mein page 3 pe the. "
        "Profile score 42 se 70+ karo — top 5 mein aa jaoge. 😮",

        "Pooja ji, is hafte 67 nearby searches miss hue — aapke competitors ko ye sab customers mile. "
        "Ek featured listing se 3x visibility milti hai. Jaanna chahogi?",
    ],

    "celebration_upsell": [
        "Shandar Rajesh bhai! 🎉 Is hafte 45 orders aaye — last week se 20% zyada! "
        "Premium listing se aur zyada customers aa sakte hain. Jaanna hai?",

        "Priya ji, 4.7 rating — area mein top 5 mein ho! 🌟 "
        "Ek featured listing se aur 50 customers mil sakte hain monthly. Details bhejun?",

        "Arun bhai, is mahine 200+ customers aaye — record! 🎉 "
        "Premium badge se trust aur badhega. Free 7-day trial try karo?",

        "Geeta ji, aapka profile 100% complete hai aur rating 4.5 — magicpin ke top merchants mein ho. "
        "Congratulations! 🙏 Aage badhne ke liye sponsored listing ke baare mein baat karein?",
    ],

    "onboarding_welcome": [
        "Welcome to magicpin, Meera ji! 🙏 Main Vera hoon, aapki business growth assistant. "
        "Pehla step: 3 photos upload karo — visibility 40% badhti hai.",

        "Swaagat hai Rakesh bhai! magicpin pe aapki nayi dukaan list ho gayi. "
        "Aaj hi menu aur photos add karo — pehle hafte mein 20+ views guarantee!",

        "Namaste [Name] ji! 🙏 Aapka magicpin account ready hai. "
        "Sirf 3 cheezein karo aaj: photo add karo, timing set karo, ek offer create karo. "
        "15 minute mein listing live aur active ho jayegi.",

        "Welcome Suresh bhai! Pehle din hi kuch shortcuts batata hoon: "
        "profile complete karo (5 min), ek introductory offer dalo (2 min), "
        "aur visibility score 60+ ho jayega. Shuru karein?",
    ],
}


def get_examples(trigger_type: str, count: int = 3) -> str:
    """Return formatted few-shot examples for a given trigger type."""
    examples = EXAMPLES.get(trigger_type, EXAMPLES.get("visibility_nudge", []))
    selected = examples[:count]
    numbered = [f"{i+1}. {ex}" for i, ex in enumerate(selected)]
    return "\n\n".join(numbered)
