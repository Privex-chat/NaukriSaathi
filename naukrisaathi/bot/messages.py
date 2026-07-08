"""
All bot-facing message templates — Hindi, English, Hinglish, Punjabi, and Marathi variants.
Every user-facing string must come from this module.

Language codes used throughout:
  "hindi" — Devanagari Hindi
  "english" — English
  "hinglish" — Hindi in Roman script (default / fallback)
  "punjabi" — Roman Punjabi (as typed on WhatsApp by most Punjabi users)
  "marathi" — Devanagari Marathi

Fallback chain:
  punjabi  → hinglish → hindi → english
  marathi  → hindi    → hinglish → english
  hindi    → hinglish → english
  english  → hinglish → hindi
  hinglish → hindi    → english
"""

# ─── Language Selection ────────────────────────────────────────

WELCOME_LANGUAGE_SELECT = (
    "Namaste! 🙏 Welcome to NaukriSaathi.\n"
    "नमस्ते! नौकरी साथी में आपका स्वागत है।\n\n"
    "Please select your language / अपनी भाषा चुनें:\n\n"
    "1. हिंदी (Hindi)\n"
    "2. English\n"
    "3. Hinglish (Mix)\n"
    "4. ਪੰਜਾਬੀ (Punjabi)\n"
    "5. मराठी (Marathi)\n\n"
    "Reply with 1, 2, 3, 4, or 5"
)

INVALID_LANGUAGE_CHOICE = {
    "hindi": "कृपया 1, 2, 3, 4, या 5 में से चुनें।",
    "english": "Please reply with 1, 2, 3, 4, or 5.",
    "hinglish": "Please 1, 2, 3, 4, ya 5 mein se choose karo.",
    "punjabi": "Please 1, 2, 3, 4, ya 5 vich se choose karo.",
    "marathi": "कृपया 1, 2, 3, 4, किंवा 5 यापैकी उत्तर द्या.",
}

# ─── Intent Selection ──────────────────────────────────────────

INTENT_SELECTION = {
    "hindi": (
        "आप क्या करना चाहते हैं?\n\n"
        "1. मैं काम ढूंढ रहा/रही हूँ (वर्कर)\n"
        "2. मुझे कोई काम करने वाला चाहिए (एम्प्लॉयर)\n\n"
        "1 या 2 भेजें"
    ),
    "english": (
        "What would you like to do?\n\n"
        "1. I'm looking for work (Worker)\n"
        "2. I need to hire someone (Employer)\n\n"
        "Reply 1 or 2"
    ),
    "hinglish": (
        "Aap kya karna chahte ho?\n\n"
        "1. Main kaam dhundh raha/rahi hoon (Worker)\n"
        "2. Mujhe koi kaam karne wala chahiye (Employer)\n\n"
        "1 ya 2 bhejo"
    ),
    "punjabi": (
        "Tusi ki karna chahunde ho?\n\n"
        "1. Main kaam labh raha/rahi haan (Worker)\n"
        "2. Mujhe koi kaam karne vala chahida hai (Employer)\n\n"
        "1 ya 2 bhejo"
    ),
    "marathi": (
        "तुम्हाला काय करायचे आहे?\n\n"
        "1. मला काम शोधायचे आहे (Worker)\n"
        "2. मला कोणाला कामावर घ्यायचे आहे (Employer)\n\n"
        "1 किंवा 2 पाठवा"
    ),
}

INVALID_INTENT_CHOICE = {
    "hindi": "कृपया 1 (वर्कर) या 2 (एम्प्लॉयर) भेजें।",
    "english": "Please reply 1 (Worker) or 2 (Employer).",
    "hinglish": "Please 1 (Worker) ya 2 (Employer) bhejo.",
    "punjabi": "Please 1 (Worker) ya 2 (Employer) bhejo.",
    "marathi": "कृपया 1 (Worker) किंवा 2 (Employer) पाठवा.",
}

# ─── Returning User — Worker ──────────────────────────────────

RETURNING_WORKER_GREETING = {
    "hindi": (
        "नमस्ते {name} जी! 🙏 वापस आने पर स्वागत है।\n\n"
        "आपकी प्रोफ़ाइल:\n"
        "काम: {skills}\n"
        "इलाका: {area}, {city}\n"
        "अनुभव: {experience} साल\n"
        "स्टेटस: {status}\n\n"
        "क्या करना है?\n"
        "1. प्रोफ़ाइल अपडेट करो\n"
        "2. {toggle_action}\n"
        "3. मुझे वर्कर चाहिए (एम्प्लॉयर)\n"
        "4. प्रोफ़ाइल हटाओ\n"
        "5. नया काम जोड़ो (Add skill)"
    ),
    "english": (
        "Hello {name}! 🙏 Welcome back.\n\n"
        "Your profile:\n"
        "Skills: {skills}\n"
        "Area: {area}, {city}\n"
        "Experience: {experience} years\n"
        "Status: {status}\n\n"
        "What would you like to do?\n"
        "1. Update profile\n"
        "2. {toggle_action}\n"
        "3. I need a worker (Employer)\n"
        "4. Delete profile\n"
        "5. Add another skill"
    ),
    "hinglish": (
        "Hello {name}! 🙏 Welcome back.\n\n"
        "Aapki profile:\n"
        "Kaam: {skills}\n"
        "Area: {area}, {city}\n"
        "Experience: {experience} saal\n"
        "Status: {status}\n\n"
        "Kya karna hai?\n"
        "1. Profile update karo\n"
        "2. {toggle_action}\n"
        "3. Mujhe worker chahiye (Employer)\n"
        "4. Profile hatao\n"
        "5. Naya kaam jodo (Add skill)"
    ),
    "punjabi": (
        "Sat Sri Akal {name}! 🙏 Wapas aao te khush aamdeed.\n\n"
        "Teri profile:\n"
        "Kaam: {skills}\n"
        "Area: {area}, {city}\n"
        "Experience: {experience} saal\n"
        "Status: {status}\n\n"
        "Ki karna hai?\n"
        "1. Profile update karo\n"
        "2. {toggle_action}\n"
        "3. Mujhe worker chahida hai (Employer)\n"
        "4. Profile hatao\n"
        "5. Naya kaam jodo (Add skill)"
    ),
    "marathi": (
        "नमस्कार {name}! 🙏 परत स्वागत आहे.\n\n"
        "तुमची profile:\n"
        "काम: {skills}\n"
        "भाग: {area}, {city}\n"
        "अनुभव: {experience} वर्षे\n"
        "Status: {status}\n\n"
        "काय करायचे आहे?\n"
        "1. Profile अपडेट करा\n"
        "2. {toggle_action}\n"
        "3. मला worker हवा आहे (Employer)\n"
        "4. Profile काढून टाका\n"
        "5. नवीन काम जोडा (Add skill)"
    ),
}

# ─── Returning User — Employer ────────────────────────────────

RETURNING_EMPLOYER_GREETING = {
    "hindi": (
        "वापस स्वागत है! 🙏\n\n"
        "आपकी पिछली searches:\n{search_history}\n\n"
        "क्या करना है?\n"
        "1. पिछली search के results दोबारा देखो\n"
        "2. नई search करो\n"
        "3. मैं वर्कर हूँ (रजिस्टर करो)"
    ),
    "english": (
        "Welcome back! 🙏\n\n"
        "Your recent searches:\n{search_history}\n\n"
        "What would you like to do?\n"
        "1. View last search results again\n"
        "2. New search\n"
        "3. I'm a worker (Register)"
    ),
    "hinglish": (
        "Welcome back! 🙏\n\n"
        "Aapki recent searches:\n{search_history}\n\n"
        "Kya karna hai?\n"
        "1. Last search ke results dobara dekho\n"
        "2. Nayi search karo\n"
        "3. Main worker hoon (Register karo)"
    ),
    "punjabi": (
        "Wapas aao te khush aamdeed! 🙏\n\n"
        "Teri recent searches:\n{search_history}\n\n"
        "Ki karna hai?\n"
        "1. Pichhli search de results dobara dekho\n"
        "2. Nayi search karo\n"
        "3. Main worker haan (Register karo)"
    ),
    "marathi": (
        "परत स्वागत! 🙏\n\n"
        "तुमच्या अलीकडच्या searches:\n{search_history}\n\n"
        "काय करायचे आहे?\n"
        "1. शेवटच्या search चे results परत पहा\n"
        "2. नवीन search करा\n"
        "3. मी worker आहे (नोंदणी करा)"
    ),
}

RETURNING_EMPLOYER_NO_HISTORY = {
    "hindi": (
        "वापस स्वागत है! 🙏\n\n"
        "क्या करना है?\n"
        "1. वर्कर ढूंढो\n"
        "2. मैं वर्कर हूँ (रजिस्टर करो)"
    ),
    "english": (
        "Welcome back! 🙏\n\n"
        "What would you like to do?\n"
        "1. Find a worker\n"
        "2. I'm a worker (Register)"
    ),
    "hinglish": (
        "Welcome back! 🙏\n\n"
        "Kya karna hai?\n"
        "1. Worker dhundho\n"
        "2. Main worker hoon (Register karo)"
    ),
    "punjabi": (
        "Wapas aao te khush aamdeed! 🙏\n\n"
        "Ki karna hai?\n"
        "1. Worker labho\n"
        "2. Main worker haan (Register karo)"
    ),
    "marathi": (
        "परत स्वागत! 🙏\n\n"
        "काय करायचे आहे?\n"
        "1. Worker शोधा\n"
        "2. मी worker आहे (नोंदणी करा)"
    ),
}

RETURNING_RESULTS_EXPIRED = {
    "hindi": "यह search 7 दिन से पुरानी है। कृपया नई search करें।",
    "english": "This search is older than 7 days. Please do a new search.",
    "hinglish": "Ye search 7 din se purani hai. Nayi search karo.",
    "punjabi": "Eh search 7 din purani hai. Nayi search karo.",
    "marathi": "ही search 7 दिवसांपेक्षा जुनी आहे. कृपया नवीन search करा.",
}

# ─── Worker Registration Flow ─────────────────────────────────

WORKER_ASK_NAME = {
    "hindi": "बढ़िया! चलिए आपको रजिस्टर करते हैं।\n\nसबसे पहले, आपका नाम क्या है?",
    "english": "Great! Let's get you registered.\n\nFirst, what is your name?",
    "hinglish": "Badhiya! Chalo register karte hain.\n\nSabse pehle, aapka naam kya hai?",
    "punjabi": "Badhiya! Chalo register karte haan.\n\nPehle, tera naam ki hai?",
    "marathi": "छान! आता नोंदणी करूया.\n\nआधी, तुमचे नाव काय आहे?",
}

WORKER_ASK_SKILL = {
    "hindi": "धन्यवाद {name} जी! 🙏\n\nआप क्या काम करते हैं? (जैसे: plumber, electrician, maid, cook, painter...)\n\nवॉइस नोट भी भेज सकते हैं।",
    "english": "Thanks {name}! 🙏\n\nWhat work do you do? (e.g., plumber, electrician, maid, cook, painter...)\n\nYou can also send a voice note.",
    "hinglish": "Thanks {name}! 🙏\n\nAap kya kaam karte ho? (jaise: plumber, electrician, maid, cook, painter...)\n\nVoice note bhi bhej sakte ho.",
    "punjabi": "Shukriya {name}! 🙏\n\nTu ki kaam karda/kardi hai? (jaise: plumber, electrician, maid, cook, painter...)\n\nVoice note vi bhej sakde ho.",
    "marathi": "धन्यवाद {name}! 🙏\n\nतुम्ही कोणते काम करता? (उदा: plumber, electrician, maid, cook, painter...)\n\nVoice note पण पाठवू शकता.",
}

WORKER_CONFIRM_SKILL = {
    "hindi": "आपका काम: *{skill}*\n\nक्या ये सही है?\nहाँ → HA\nनहीं → NAHI",
    "english": "Your skill: *{skill}*\n\nIs this correct?\nYes → HA\nNo → NAHI",
    "hinglish": "Aapka kaam: *{skill}*\n\nKya ye sahi hai?\nHaan → HA\nNahi → NAHI",
    "punjabi": "Tera kaam: *{skill}*\n\nKi eh sahi hai?\nHaan → HA\nNahi → NAHI",
    "marathi": "तुमचे काम: *{skill}*\n\nहे बरोबर आहे का?\nहो → HA\nनाही → NAHI",
}

WORKER_ASK_MORE_SKILLS = {
    "hindi": (
        "क्या आप कोई और काम भी करते हैं? (Max 2 और)\n"
        "जैसे: maid जो cooking भी करे, या electrician जो AC repair भी करे\n\n"
        "बताओ या SKIP भेजो अगर नहीं।"
    ),
    "english": (
        "Do you do any other work too? (Max 2 more)\n"
        "e.g., maid who also cooks, or electrician who also does AC repair\n\n"
        "Tell me or send SKIP if not."
    ),
    "hinglish": (
        "Aur koi kaam bhi karte ho? (Max 2 aur)\n"
        "Jaise: maid jo cooking bhi kare, ya electrician jo AC repair bhi kare\n\n"
        "Batao ya SKIP bhejo agar nahi."
    ),
    "punjabi": (
        "Hor koi kaam vi karda/kardi hai? (Max 2 hor)\n"
        "Jaise: maid jo cooking vi kare, ya electrician jo AC repair vi kare\n\n"
        "Dasso ya SKIP bhejo je nahi."
    ),
    "marathi": (
        "तुम्ही आणखी कोणते काम करता? (जास्तीत जास्त 2 आणखी)\n"
        "उदा: maid जी cooking पण करते, किंवा electrician जो AC repair पण करतो\n\n"
        "सांगा किंवा SKIP पाठवा जर नाही."
    ),
}

WORKER_SKILLS_ADDED = {
    "hindi": "✅ जोड़ दिया: {skill}\n\nऔर कुछ? या SKIP भेजो।",
    "english": "✅ Added: {skill}\n\nAnything else? Or send SKIP.",
    "hinglish": "✅ Jod diya: {skill}\n\nAur kuch? Ya SKIP bhejo.",
    "punjabi": "✅ Jod ditta: {skill}\n\nHor kuch? Ya SKIP bhejo.",
    "marathi": "✅ जोडले: {skill}\n\nआणखी काही? किंवा SKIP पाठवा.",
}

WORKER_SKILLS_MAXED = {
    "hindi": "आपके 3 काम रजिस्टर हो गए: {skills}",
    "english": "You have 3 skills registered: {skills}",
    "hinglish": "Aapke 3 kaam register ho gaye: {skills}",
    "punjabi": "Tere 3 kaam register ho gaye: {skills}",
    "marathi": "तुमचे 3 कौशल्ये नोंदणी झाली: {skills}",
}

WORKER_ASK_AREA = {
    "hindi": "आप किस इलाके / मोहल्ले में काम करते हैं?",
    "english": "Which area / neighbourhood do you work in?",
    "hinglish": "Aap kis area / mohalle mein kaam karte ho?",
    "punjabi": "Tu kis area / mohalle vich kaam karda/kardi hai?",
    "marathi": "तुम्ही कोणत्या भागात / परिसरात काम करता?",
}

WORKER_ASK_CITY = {
    "hindi": "आपका शहर कौन सा है?",
    "english": "Which city are you in?",
    "hinglish": "Aapka city kaunsa hai?",
    "punjabi": "Tera shahar kaun sa hai?",
    "marathi": "तुमचे शहर कोणते आहे?",
}

WORKER_ASK_RADIUS = {
    "hindi": (
        "आप कितनी दूर तक काम करने जा सकते हैं?\n\n"
        "1. सिर्फ अपने इलाके में (5 km)\n"
        "2. आसपास के इलाके भी (10-15 km)\n"
        "3. पूरे शहर में"
    ),
    "english": (
        "How far can you travel for work?\n\n"
        "1. Only my area (5 km)\n"
        "2. Nearby areas too (10-15 km)\n"
        "3. Anywhere in the city"
    ),
    "hinglish": (
        "Kitni door tak kaam karne jaa sakte ho?\n\n"
        "1. Sirf apne area mein (5 km)\n"
        "2. Nearby areas bhi (10-15 km)\n"
        "3. Poore city mein"
    ),
    "punjabi": (
        "Kitni door tak kaam karne ja sakda/sakdi hai?\n\n"
        "1. Sirf apne area vich (5 km)\n"
        "2. Kareeb de areas vi (10-15 km)\n"
        "3. Poore shahar vich"
    ),
    "marathi": (
        "तुम्ही किती दूर काम करायला जाऊ शकता?\n\n"
        "1. फक्त माझ्या भागात (5 km)\n"
        "2. जवळच्या भागांमध्ये पण (10-15 km)\n"
        "3. पूर्ण शहरात"
    ),
}

WORKER_ASK_EXPERIENCE = {
    "hindi": "कितने साल का अनुभव है? (सिर्फ नंबर भेजें, जैसे: 5)",
    "english": "How many years of experience? (Just send the number, e.g., 5)",
    "hinglish": "Kitne saal ka experience hai? (Sirf number bhejo, jaise: 5)",
    "punjabi": "Kitne saal da experience hai? (Sirf number bhejo, jaise: 5)",
    "marathi": "किती वर्षांचा अनुभव आहे? (फक्त नंबर पाठवा, उदा: 5)",
}

WORKER_ASK_LANGUAGES = {
    "hindi": "आप कौन-कौन सी भाषाएं बोल सकते हैं?\n(जैसे: Hindi, English, Marathi, Punjabi)",
    "english": "Which languages do you speak?\n(e.g., Hindi, English, Marathi, Punjabi)",
    "hinglish": "Aap kaunsi languages bol sakte ho?\n(jaise: Hindi, English, Marathi, Punjabi)",
    "punjabi": "Tu kaun kaun si languages bol sakda/sakdi hai?\n(jaise: Punjabi, Hindi, English)",
    "marathi": "तुम्ही कोणत्या भाषा बोलता?\n(उदा: Marathi, Hindi, English, Punjabi)",
}

WORKER_ASK_PHOTO = {
    "hindi": "क्या आप अपनी फोटो भेजना चाहेंगे? (वैकल्पिक)\n\nSKIP भेजें अगर नहीं भेजना।",
    "english": "Would you like to send your photo? (Optional)\n\nSend SKIP to skip this step.",
    "hinglish": "Apni photo bhejna chahoge? (Optional)\n\nSKIP bhejo agar nahi bhejna.",
    "punjabi": "Apni photo bhejna chahunda/chahundi hai? (Optional)\n\nSKIP bhejo je nahi bhejna.",
    "marathi": "तुम्हाला तुमचा फोटो पाठवायचा आहे का? (ऐच्छिक)\n\nSKIP पाठवा जर नको असेल.",
}

WORKER_REGISTRATION_COMPLETE = {
    "hindi": (
        "बधाई हो {name} जी! आपका रजिस्ट्रेशन हो गया!\n\n"
        "काम: {skill}\n"
        "इलाका: {area}, {city}\n"
        "अनुभव: {experience} साल\n"
        "भाषाएं: {languages}\n\n"
        "जब भी आपके इलाके में कोई {skill} ढूंढेगा, आपका नंबर मिलेगा।\n\n"
        "Commands:\n"
        "• PAUSE — लिस्टिंग रोकें\n"
        "• RESUME — लिस्टिंग चालू करें\n"
        "• UPDATE — जानकारी बदलें\n"
        "• STOP — प्रोफाइल हटाएं"
    ),
    "english": (
        "Congratulations {name}! Registration complete!\n\n"
        "Skill: {skill}\n"
        "Area: {area}, {city}\n"
        "Experience: {experience} years\n"
        "Languages: {languages}\n\n"
        "Whenever someone in your area searches for {skill}, they'll get your number.\n\n"
        "Commands:\n"
        "• PAUSE — Pause your listing\n"
        "• RESUME — Resume your listing\n"
        "• UPDATE — Update your info\n"
        "• STOP — Remove your profile"
    ),
    "hinglish": (
        "Badhai ho {name}! Registration complete!\n\n"
        "Kaam: {skill}\n"
        "Area: {area}, {city}\n"
        "Experience: {experience} saal\n"
        "Languages: {languages}\n\n"
        "Jab bhi aapke area mein koi {skill} dhundhega, aapka number milega.\n\n"
        "Commands:\n"
        "• PAUSE — Listing rok do\n"
        "• RESUME — Listing chalu karo\n"
        "• UPDATE — Info badlo\n"
        "• STOP — Profile hatao"
    ),
    "punjabi": (
        "Vadhai ho {name}! Registration ho gayi!\n\n"
        "Kaam: {skill}\n"
        "Area: {area}, {city}\n"
        "Experience: {experience} saal\n"
        "Languages: {languages}\n\n"
        "Jad vi tera area vich koi {skill} labhe, tera number milega.\n\n"
        "Commands:\n"
        "• PAUSE — Listing rok do\n"
        "• RESUME — Listing chalu karo\n"
        "• UPDATE — Info badlo\n"
        "• STOP — Profile hatao"
    ),
    "marathi": (
        "अभिनंदन {name}! नोंदणी पूर्ण झाली!\n\n"
        "काम: {skill}\n"
        "भाग: {area}, {city}\n"
        "अनुभव: {experience} वर्षे\n"
        "भाषा: {languages}\n\n"
        "जेव्हाही तुमच्या भागात कोणी {skill} शोधेल, त्यांना तुमचा नंबर मिळेल.\n\n"
        "Commands:\n"
        "• PAUSE — नोंदणी थांबवा\n"
        "• RESUME — नोंदणी सुरू करा\n"
        "• UPDATE — माहिती बदला\n"
        "• STOP — Profile काढून टाका"
    ),
}

WORKER_SKILL_RETRY = {
    "hindi": "माफ कीजिए, मुझे आपका काम समझ नहीं आया। कृपया दोबारा बताएं।",
    "english": "Sorry, I couldn't understand your skill. Please try again.",
    "hinglish": "Sorry, mujhe aapka kaam samajh nahi aaya. Dobara batao.",
    "punjabi": "Maafi, mujhe tera kaam samajh nahi aaya. Dobara dasso.",
    "marathi": "माफ करा, मला तुमचे काम समजले नाही. कृपया पुन्हा सांगा.",
}

WORKER_ALREADY_REGISTERED = {
    "hindi": (
        "आप पहले से registered हैं *{name}* ({skill}) के रूप में।\n\n"
        "1. प्रोफ़ाइल अपडेट करो\n"
        "2. ठीक है, जैसा है रहने दो"
    ),
    "english": (
        "You're already registered as *{name}* ({skill}).\n\n"
        "1. Update profile\n"
        "2. Keep as is"
    ),
    "hinglish": (
        "Aap already registered ho *{name}* ({skill}) ke roop mein.\n\n"
        "1. Profile update karo\n"
        "2. Theek hai, rehne do"
    ),
    "punjabi": (
        "Tu pehle ton hi registered hai *{name}* ({skill}) de roop vich.\n\n"
        "1. Profile update karo\n"
        "2. Theek hai, rehne do"
    ),
    "marathi": (
        "तुम्ही आधीच *{name}* ({skill}) म्हणून नोंदणीकृत आहात.\n\n"
        "1. Profile अपडेट करा\n"
        "2. ठीक आहे, तसेच राहू द्या"
    ),
}

# ─── Disambiguation Menu ───────────────────────────────────────

DISAMBIGUATION_HEADER = {
    "hindi": "भाई कौनसा काम करते हो? चुनें:",
    "english": "Which type of work do you do? Choose:",
    "hinglish": "Bhai kaunsa kaam karte ho? Choose karo:",
    "punjabi": "Yaar ki kaam karda/kardi hai? Choose karo:",
    "marathi": "भाऊ, कोणते काम करतो/करतो? निवडा:",
}

DISAMBIGUATION_OTHER = {
    "hindi": "कुछ और — बताओ क्या करते हो",
    "english": "Something else — tell me what you do",
    "hinglish": "Kuch aur — batao kya karte ho",
    "punjabi": "Hor kuch — dasso ki karda/kardi hai",
    "marathi": "आणखी काही — सांगा तुम्ही काय करता",
}

# ─── Employer Search Flow ──────────────────────────────────────

EMPLOYER_ASK_SKILL = {
    "hindi": "आपको किस तरह का वर्कर चाहिए?\n(जैसे: plumber, electrician, maid, cook, painter...)",
    "english": "What kind of worker do you need?\n(e.g., plumber, electrician, maid, cook, painter...)",
    "hinglish": "Aapko kis type ka worker chahiye?\n(jaise: plumber, electrician, maid, cook, painter...)",
    "punjabi": "Tenu kis tarah da worker chahida hai?\n(jaise: plumber, electrician, maid, cook, painter...)",
    "marathi": "तुम्हाला कोणत्या प्रकारचा worker हवा आहे?\n(उदा: plumber, electrician, maid, cook, painter...)",
}

EMPLOYER_ASK_AREA = {
    "hindi": "किस इलाके / मोहल्ले में चाहिए?",
    "english": "Which area / neighbourhood do you need them in?",
    "hinglish": "Kis area / mohalle mein chahiye?",
    "punjabi": "Kis area / mohalle vich chahida hai?",
    "marathi": "कोणत्या भागात / परिसरात हवे आहे?",
}

EMPLOYER_ASK_CITY = {
    "hindi": "कौन से शहर में? (जैसे: Chandigarh, Dera Bassi, Mohali...)",
    "english": "Which city? (e.g., Chandigarh, Dera Bassi, Mohali...)",
    "hinglish": "Kaunse city mein? (jaise: Chandigarh, Dera Bassi, Mohali...)",
    "punjabi": "Kaun se shahar vich? (jaise: Chandigarh, Dera Bassi, Mohali...)",
    "marathi": "कोणत्या शहरात? (उदा: Chandigarh, Pune, Mumbai, Nashik...)",
}

EMPLOYER_CONFIRM_SEARCH = {
    "hindi": "समझ गया! {area} में {skill} ढूंढ रहे हो?\n\nConfirm करें: HA / NAHI",
    "english": "Got it! Looking for {skill} in {area}?\n\nConfirm: HA / NAHI",
    "hinglish": "Samajh gaya! {area} mein {skill} dhundh rahe ho?\n\nConfirm karo: HA / NAHI",
    "punjabi": "Samajh gaya! {area} vich {skill} labh rahe ho?\n\nConfirm karo: HA / NAHI",
    "marathi": "समजले! {area} मध्ये {skill} शोधत आहात?\n\nConfirm करा: HA / NAHI",
}

EMPLOYER_ASK_LANGUAGE_PREF = {
    "hindi": (
        "Optional: Kya aap kisi khaas language bolne wale worker chahte ho?\n\n"
        "1. Koi bhi chalega\n"
        "2. Hindi\n"
        "3. English\n"
        "4. Punjabi\n"
        "5. Marathi\n"
        "6. Koi aur — type karo"
    ),
    "english": (
        "Optional: Would you prefer a worker who speaks a specific language?\n\n"
        "1. Any language is fine\n"
        "2. Hindi\n"
        "3. English\n"
        "4. Punjabi\n"
        "5. Marathi\n"
        "6. Other — type it"
    ),
    "hinglish": (
        "Optional: Kya aap kisi specific language bolne wale worker chahte ho?\n\n"
        "1. Koi bhi chalega\n"
        "2. Hindi\n"
        "3. English\n"
        "4. Punjabi\n"
        "5. Marathi\n"
        "6. Koi aur — type karo"
    ),
    "punjabi": (
        "Optional: Ki tu koi specific language bolne vale worker chahunda/chahundi hai?\n\n"
        "1. Koi vi chalega\n"
        "2. Punjabi\n"
        "3. Hindi\n"
        "4. English\n"
        "5. Marathi\n"
        "6. Hor koi — type karo"
    ),
    "marathi": (
        "Optional: तुम्हाला एखाद्या विशिष्ट भाषेचा worker हवा आहे का?\n\n"
        "1. कोणतीही भाषा चालेल\n"
        "2. Marathi\n"
        "3. Hindi\n"
        "4. English\n"
        "5. Punjabi\n"
        "6. इतर — टाइप करा"
    ),
}

EMPLOYER_PAYMENT_PROMPT = {
    "hindi": (
        "{count} {skill} available hain aapke area mein!\n\n"
        "Unki details paane ke liye sirf ₹{price} pay karo:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — sab chalega)"
    ),
    "english": (
        "{count} {skill}(s) available in your area!\n\n"
        "Pay just ₹{price} to get their contact details:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — all accepted)"
    ),
    "hinglish": (
        "{count} {skill} available hain aapke area mein!\n\n"
        "Unki details paane ke liye sirf ₹{price} pay karo:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — sab chalega)"
    ),
    "punjabi": (
        "{count} {skill} tere area vich available hain!\n\n"
        "Unna di details laen lyi sirf ₹{price} pay karo:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — sab chalega)"
    ),
    "marathi": (
        "तुमच्या भागात {count} {skill} उपलब्ध आहेत!\n\n"
        "त्यांचे details मिळवण्यासाठी फक्त ₹{price} pay करा:\n"
        "{payment_link}\n\n"
        "(Google Pay, PhonePe, Paytm — सर्व स्वीकारले जातात)"
    ),
}

EMPLOYER_FREE_SEARCH = {
    "hindi": "Aaj free hai! Yeh rahi aapke area ke workers ki list:",
    "english": "It's free today! Here are the workers in your area:",
    "hinglish": "Aaj free hai! Yeh rahi aapke area ke workers ki list:",
    "punjabi": "Aaj free hai! Eh rahi tere area de workers di list:",
    "marathi": "आज मोफत आहे! हे तुमच्या भागातील workers आहेत:",
}

EMPLOYER_NO_WORKERS = {
    "hindi": "माफ कीजिए, अभी आपके इलाके में कोई {skill} registered नहीं है। हम जल्दी ही और वर्कर्स जोड़ रहे हैं।",
    "english": "Sorry, no {skill} is currently registered in your area. We're adding more workers soon.",
    "hinglish": "Sorry, abhi aapke area mein koi {skill} registered nahi hai. Hum jaldi aur workers add kar rahe hain.",
    "punjabi": "Maafi, hun tere area vich koi {skill} registered nahi hai. Assi jaldi hor workers add kar rahe haan.",
    "marathi": "माफ करा, सध्या तुमच्या भागात कोणताही {skill} नोंदणीकृत नाही. आम्ही लवकरच अधिक workers जोडत आहोत.",
}

EMPLOYER_PAYMENT_SUCCESS = {
    "hindi": "✅ Payment mila! Yahan hain aapke area ke workers:",
    "english": "✅ Payment received! Here are workers in your area:",
    "hinglish": "✅ Payment mila! Yahan hain aapke area ke workers:",
    "punjabi": "✅ Payment mil gaya! Eh hain tere area de workers:",
    "marathi": "✅ Payment मिळाले! हे तुमच्या भागातील workers आहेत:",
}

EMPLOYER_PAYMENT_PENDING = {
    "hindi": "Payment abhi tak nahi mila. Kya aapne pay kiya? Link dobara:\n{payment_link}",
    "english": "Payment not yet received. Did you pay? Here's the link again:\n{payment_link}",
    "hinglish": "Payment abhi tak nahi mila. Kya aapne pay kiya? Link dobara:\n{payment_link}",
    "punjabi": "Payment hun tak nahi milya. Ki tune pay kita? Link dobara:\n{payment_link}",
    "marathi": "Payment अद्याप मिळाले नाही. तुम्ही pay केले का? Link पुन्हा:\n{payment_link}",
}

# ─── Special Commands ──────────────────────────────────────────

PAUSE_CONFIRMED = {
    "hindi": "आपकी लिस्टिंग रोक दी गई है। RESUME भेजें जब दोबारा चालू करना हो।",
    "english": "Your listing has been paused. Send RESUME when you're available again.",
    "hinglish": "Aapki listing rok di gayi hai. RESUME bhejo jab dobara chalu karna ho.",
    "punjabi": "Teri listing rok di gayi hai. RESUME bhejo jad dobara chalu karna hove.",
    "marathi": "तुमची listing थांबवली आहे. पुन्हा सुरू करायची असेल तेव्हा RESUME पाठवा.",
}

RESUME_CONFIRMED = {
    "hindi": "आपकी लिस्टिंग फिर से चालू है! अब लोग आपको ढूंढ पाएंगे।",
    "english": "Your listing is active again! People can find you now.",
    "hinglish": "Aapki listing phir se chalu hai! Ab log aapko dhundh payenge.",
    "punjabi": "Teri listing phir ton chalu hai! Hun log tenu labh sakde ne.",
    "marathi": "तुमची listing पुन्हा सुरू आहे! आता लोक तुम्हाला शोधू शकतात.",
}

UPDATE_STARTED = {
    "hindi": "चलिए आपकी जानकारी अपडेट करते हैं। यह आपकी अभी की प्रोफ़ाइल है:",
    "english": "Let's update your info. Here's your current profile:",
    "hinglish": "Chalo aapki info update karte hain. Yeh aapki abhi ki profile hai:",
    "punjabi": "Chalo teri info update karte haan. Eh teri hun di profile hai:",
    "marathi": "चला तुमची माहिती अपडेट करूया. ही तुमची सध्याची profile आहे:",
}

# ─── Add Another Skill ────────────────────────────────────────

WORKER_ADD_SKILL_ASK = {
    "hindi": (
        "आप और कौनसा काम करते हो? बताओ:\n"
        "जैसे: \"cooking bhi karta hoon\" या \"AC repair\"\n\n"
        "Cancel करना है? *NAHI* भेजो।"
    ),
    "english": (
        "What other work do you do? Tell me:\n"
        "e.g. \"I also cook\" or \"AC repair\"\n\n"
        "Want to cancel? Send *NAHI*."
    ),
    "hinglish": (
        "Aap aur kaunsa kaam karte ho? Batao:\n"
        "Jaise: \"cooking bhi karta hoon\" ya \"AC repair\"\n\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "punjabi": (
        "Tusi hor kehda kaam karde ho? Dasso:\n"
        "Jaise: \"cooking vi karda haan\" ya \"AC repair\"\n\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "marathi": (
        "तुम्ही आणखी कोणते काम करता? सांगा:\n"
        "उदा: \"cooking pan karto\" किंवा \"AC repair\"\n\n"
        "रद्द करायचे? *NAHI* पाठवा."
    ),
}

WORKER_SKILL_ADDED_OK = {
    "hindi": (
        "✅ हो गया! अब आप इन कामों के लिए मिलोगे:\n{skills}\n\n"
        "*HI* भेजो menu के लिए।"
    ),
    "english": (
        "✅ Done! You'll now show up for:\n{skills}\n\n"
        "Send *HI* for the menu."
    ),
    "hinglish": (
        "✅ Ho gaya! Ab aap in kaamon ke liye miloge:\n{skills}\n\n"
        "*HI* bhejo menu ke liye."
    ),
    "punjabi": (
        "✅ Ho gaya! Hun tusi inna kamma layi milo ge:\n{skills}\n\n"
        "*HI* bhejo menu layi."
    ),
    "marathi": (
        "✅ झाले! आता तुम्ही या कामांसाठी दिसाल:\n{skills}\n\n"
        "Menu साठी *HI* पाठवा."
    ),
}

WORKER_SKILL_ALREADY_HAVE = {
    "hindi": "यह काम पहले से आपकी प्रोफ़ाइल में है। कुछ और? या *NAHI* भेजो।",
    "english": "That skill is already on your profile. Anything else? Or send *NAHI*.",
    "hinglish": "Yeh kaam pehle se aapki profile mein hai. Kuch aur? Ya *NAHI* bhejo.",
    "punjabi": "Eh kaam pehla ton hi teri profile vich hai. Hor kuch? Ya *NAHI* bhejo.",
    "marathi": "हे काम आधीच तुमच्या profile मध्ये आहे. आणखी काही? किंवा *NAHI* पाठवा.",
}

STOP_CONFIRMED = {
    "hindi": "आपकी प्रोफाइल हटा दी गई है। अगर दोबारा रजिस्टर करना हो तो Hi भेजें।",
    "english": "Your profile has been removed. Send Hi to register again.",
    "hinglish": "Aapki profile hata di gayi hai. Dobara register karna ho to Hi bhejo.",
    "punjabi": "Teri profile hata di gayi hai. Dobara register karna hove tan Hi bhejo.",
    "marathi": "तुमची profile काढली आहे. पुन्हा नोंदणी करायची असेल तर Hi पाठवा.",
}

NOT_REGISTERED = {
    "hindi": "आप अभी रजिस्टर नहीं हैं। Hi भेजें रजिस्ट्रेशन शुरू करने के लिए।",
    "english": "You're not registered yet. Send Hi to start registration.",
    "hinglish": "Aap abhi register nahi ho. Hi bhejo registration start karne ke liye.",
    "punjabi": "Tu hun registered nahi hai. Hi bhejo registration shuru karan lyi.",
    "marathi": "तुम्ही अद्याप नोंदणीकृत नाही. नोंदणी सुरू करण्यासाठी Hi पाठवा.",
}

# ─── Error / Fallback ─────────────────────────────────────────

GENERIC_ERROR = {
    "hindi": "माफ कीजिए, कुछ गड़बड़ हो गई। कृपया दोबारा कोशिश करें।",
    "english": "Sorry, something went wrong. Please try again.",
    "hinglish": "Sorry, kuch gadbad ho gayi. Dobara try karo.",
    "punjabi": "Maafi, kuch gadbad ho gayi. Dobara try karo.",
    "marathi": "माफ करा, काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.",
}

UNKNOWN_COMMAND = {
    "hindi": "मुझे समझ नहीं आया। कृपया Hi भेजें शुरू करने के लिए।",
    "english": "I didn't understand that. Please send Hi to start.",
    "hinglish": "Mujhe samajh nahi aaya. Hi bhejo start karne ke liye.",
    "punjabi": "Mujhe samajh nahi aaya. Hi bhejo shuru karan lyi.",
    "marathi": "मला समजले नाही. सुरू करण्यासाठी Hi पाठवा.",
}

# ─── Daily LLM Budget Cutoff ───────────────────────────────────

LLM_BUDGET_EXCEEDED = {
    "hindi": (
        "आपने आज बहुत सारे messages भेज दिए हैं। 🙏\n"
        "कृपया कल दोबारा try करें — तब तक आपकी profile safe है।"
    ),
    "english": (
        "You've sent a lot of messages today. 🙏\n"
        "Please try again tomorrow — your profile is safe until then."
    ),
    "hinglish": (
        "Aapne aaj bahut saare messages bhej diye hain. 🙏\n"
        "Kripya kal dobara try karein — tab tak aapki profile safe hai."
    ),
    "punjabi": (
        "Tusi ajj bahut saare messages bhej ditte ne. 🙏\n"
        "Kripya kal dobara try karo — tab tak teri profile safe hai."
    ),
    "marathi": (
        "तुम्ही आज खूप messages पाठवले आहेत. 🙏\n"
        "कृपया उद्या पुन्हा try करा — तोपर्यंत तुमची profile safe आहे."
    ),
}

# ─── Voice Transcription Fallback ──────────────────────────────

VOICE_TRANSCRIPTION_FAILED = {
    "hindi": (
        "माफ कीजिए, आपकी वॉइस नोट समझ नहीं आई।\n\n"
        "कृपया दोबारा रिकॉर्ड करें या text में लिखकर भेजें।"
    ),
    "english": (
        "Sorry, I couldn't understand your voice note.\n\n"
        "Please try recording again or type your message as text."
    ),
    "hinglish": (
        "Sorry, aapki voice note samajh nahi aayi.\n\n"
        "Dobara record karo ya text mein likh ke bhejo."
    ),
    "punjabi": (
        "Maafi, teri voice note samajh nahi aayi.\n\n"
        "Dobara record karo ya text vich likh ke bhejo."
    ),
    "marathi": (
        "माफ करा, तुमची voice note समजली नाही.\n\n"
        "पुन्हा record करा किंवा text मध्ये लिहून पाठवा."
    ),
}

# ─── Global HELP Command ──────────────────────────────────────

HELP_MESSAGE = {
    "hindi": (
        "*NaukriSaathi — कमांड लिस्ट*\n\n"
        "• *HI* / *RESET* — शुरू से शुरू करो\n"
        "• *HELP* — यह list दिखाओ\n"
        "• *LANGUAGE* — भाषा बदलें\n\n"
        "Workers के लिए:\n"
        "• *PAUSE* — लिस्टिंग रोकें\n"
        "• *RESUME* — लिस्टिंग चालू करें\n"
        "• *UPDATE* — प्रोफ़ाइल बदलें\n"
        "• *VERIFY* — Verified badge लें (ID check)\n"
        "• *PHOTO* — फोटो / voice intro बदलें\n"
        "• *REPORT* — गलत व्यवहार वाले employer की शिकायत करें\n"
        "• *STOP* — प्रोफ़ाइल हटाएं\n\n"
        "किसी भी समय *HI* भेजें menu पर वापस जाने के लिए।"
    ),
    "english": (
        "*NaukriSaathi — Command List*\n\n"
        "• *HI* / *RESET* — Start from scratch\n"
        "• *HELP* — Show this list\n"
        "• *LANGUAGE* — Change language\n\n"
        "For Workers:\n"
        "• *PAUSE* — Pause listing\n"
        "• *RESUME* — Resume listing\n"
        "• *UPDATE* — Update profile\n"
        "• *VERIFY* — Get the Verified badge (ID check)\n"
        "• *PHOTO* — Change your photo / voice intro\n"
        "• *REPORT* — Report an employer who misbehaved\n"
        "• *STOP* — Delete profile\n\n"
        "Send *HI* anytime to get back to the main menu."
    ),
    "hinglish": (
        "*NaukriSaathi — Command List*\n\n"
        "• *HI* / *RESET* — Shuru se start karo\n"
        "• *HELP* — Ye list dikhao\n"
        "• *LANGUAGE* — Bhasha badlo\n\n"
        "Workers ke liye:\n"
        "• *PAUSE* — Listing rok do\n"
        "• *RESUME* — Listing chalu karo\n"
        "• *UPDATE* — Profile badlo\n"
        "• *VERIFY* — Verified badge lo (ID check)\n"
        "• *PHOTO* — Photo / voice intro badlo\n"
        "• *REPORT* — Galat vyavhaar wale employer ki shikayat karo\n"
        "• *STOP* — Profile hatao\n\n"
        "Kabhi bhi *HI* bhejo main menu par wapas aane ke liye."
    ),
    "punjabi": (
        "*NaukriSaathi — Command List*\n\n"
        "• *HI* / *RESET* — Shuru ton start karo\n"
        "• *HELP* — Eh list dikhao\n"
        "• *LANGUAGE* — Bhasha badlo\n\n"
        "Workers layi:\n"
        "• *PAUSE* — Listing rok do\n"
        "• *RESUME* — Listing chalu karo\n"
        "• *UPDATE* — Profile badlo\n"
        "• *VERIFY* — Verified badge lo (ID check)\n"
        "• *PHOTO* — Photo / voice intro badlo\n"
        "• *REPORT* — Galat vyavhaar wale employer di shikayat karo\n"
        "• *STOP* — Profile hatao\n\n"
        "Kadde vi *HI* bhejo main menu te wapas aun layi."
    ),
    "marathi": (
        "*NaukriSaathi — Command List*\n\n"
        "• *HI* / *RESET* — सुरुवातीपासून सुरू करा\n"
        "• *HELP* — ही list दाखवा\n"
        "• *LANGUAGE* — भाषा बदला\n\n"
        "Workers साठी:\n"
        "• *PAUSE* — Listing थांबवा\n"
        "• *RESUME* — Listing सुरू करा\n"
        "• *UPDATE* — Profile बदला\n"
        "• *VERIFY* — Verified badge घ्या (ID check)\n"
        "• *PHOTO* — Photo / voice intro बदला\n"
        "• *REPORT* — गैरवर्तन करणाऱ्या employer ची तक्रार करा\n"
        "• *STOP* — Profile काढा\n\n"
        "मुख्य menu वर परत येण्यासाठी केव्हाही *HI* पाठवा."
    ),
}

# ─── No Workers Follow-Up (Phase 2) ───────────────────────────

EMPLOYER_NO_WORKERS_NOTIFY_ASK = {
    "hindi": (
        "अभी {area} में कोई {skill} registered नहीं है।\n\n"
        "क्या हम आपको बता दें जब कोई {skill} join करे? "
        "आपको free में एक message भेज देंगे।\n\n"
        "*HA* — हाँ, मुझे बताओ\n"
        "*NAHI* — कुछ और search करो"
    ),
    "english": (
        "No {skill} is currently registered in {area}.\n\n"
        "Would you like us to notify you when a {skill} joins? "
        "We'll send you one free message.\n\n"
        "*HA* — Yes, notify me\n"
        "*NAHI* — Search for something else"
    ),
    "hinglish": (
        "Abhi {area} mein koi {skill} registered nahi hai.\n\n"
        "Kya hum aapko bata dein jab koi {skill} join kare? "
        "Aapko free mein ek message bhej denge.\n\n"
        "*HA* — Haan, mujhe batao\n"
        "*NAHI* — Kuch aur search karo"
    ),
    "punjabi": (
        "Hun {area} vich koi {skill} registered nahi hai.\n\n"
        "Ki assi tenu dasiye jad koi {skill} join kare? "
        "Tenu free vich ik message bhej denge.\n\n"
        "*HA* — Haan, mujhe dasso\n"
        "*NAHI* — Kuch hor search karo"
    ),
    "marathi": (
        "सध्या {area} मध्ये कोणताही {skill} नोंदणीकृत नाही.\n\n"
        "जेव्हा एखादा {skill} join करेल तेव्हा आम्ही तुम्हाला सांगावे का? "
        "आम्ही तुम्हाला एक मोफत message पाठवू.\n\n"
        "*HA* — हो, मला सांगा\n"
        "*NAHI* — दुसरे काही search करा"
    ),
}

EMPLOYER_NOTIFY_REGISTERED = {
    "hindi": (
        "✅ हो गया! जब {skill} आपके इलाके में register होगा, "
        "आपको WhatsApp पर message मिल जाएगा।\n\n"
        "तब तक कुछ और search करना है? बस बता दो।"
    ),
    "english": (
        "✅ Done! When a {skill} registers in your area, "
        "you'll get a WhatsApp message.\n\n"
        "Want to search for something else meanwhile? Just tell me."
    ),
    "hinglish": (
        "✅ Ho gaya! Jab {skill} aapke area mein register hoga, "
        "aapko WhatsApp par message mil jayega.\n\n"
        "Tab tak kuch aur search karna hai? Bas bata do."
    ),
    "punjabi": (
        "✅ Ho gaya! Jad {skill} tere area vich register hoga, "
        "tenu WhatsApp te message mil javega.\n\n"
        "Tab tak kuch hor search karna hai? Bas dasso."
    ),
    "marathi": (
        "✅ झाले! जेव्हा {skill} तुमच्या भागात नोंदणी करेल, "
        "तुम्हाला WhatsApp वर message येईल.\n\n"
        "तोपर्यंत आणखी काही search करायचे आहे का? फक्त सांगा."
    ),
}

# ─── Multi-Search Session ─────────────────────────────────────

EMPLOYER_SEARCH_AGAIN_PROMPT = {
    "hindi": (
        "और कुछ चाहिए?\n\n"
        "*NEW* भेजो नई search के लिए\n"
        "*MENU* भेजो main menu के लिए\n"
        "या सीधे नया skill बता दो — जैसे \"electrician chahiye\""
    ),
    "english": (
        "Need anything else?\n\n"
        "Send *NEW* for a new search\n"
        "Send *MENU* for main menu\n"
        "Or just tell me a new skill — like \"need an electrician\""
    ),
    "hinglish": (
        "Aur kuch chahiye?\n\n"
        "*NEW* bhejo nayi search ke liye\n"
        "*MENU* bhejo main menu ke liye\n"
        "Ya seedha naya skill bata do — jaise \"electrician chahiye\""
    ),
    "punjabi": (
        "Hor kuch chahida hai?\n\n"
        "*NEW* bhejo nayi search layi\n"
        "*MENU* bhejo main menu layi\n"
        "Ya seedha naya skill dasso — jaise \"electrician chahida hai\""
    ),
    "marathi": (
        "आणखी काही हवे आहे का?\n\n"
        "*NEW* पाठवा नवीन search साठी\n"
        "*MENU* पाठवा main menu साठी\n"
        "किंवा थेट नवीन skill सांगा — जसे \"electrician hava ahe\""
    ),
}

# ─── Worker Lead Digest (Phase 3) ─────────────────────────────

WORKER_LEAD_DIGEST_SINGLE = {
    "hindi": (
        "{name} जी, नमस्ते!\n\n"
        "पिछले 24 घंटे में *1 employer* ने आपका नंबर {area} में {skill} के लिए लिया है।\n\n"
        "वो जल्दी call कर सकते हैं। कृपया phone ready रखें।\n\n"
        "अगर आप busy हैं तो *PAUSE* भेजें।"
    ),
    "english": (
        "Hi {name}!\n\n"
        "In the last 24 hours, *1 employer* picked up your number for {skill} in {area}.\n\n"
        "They may call you soon. Please keep your phone ready.\n\n"
        "If you're busy, send *PAUSE*."
    ),
    "hinglish": (
        "Namaste {name}!\n\n"
        "Pichhle 24 ghante mein *1 employer* ne aapka number {area} mein {skill} ke liye liya hai.\n\n"
        "Wo jaldi call kar sakte hain. Phone ready rakhein.\n\n"
        "Agar busy ho to *PAUSE* bhejein."
    ),
    "punjabi": (
        "Sat Sri Akal {name}!\n\n"
        "Pichhle 24 ghante vich *1 employer* ne tera number {area} vich {skill} layi liya hai.\n\n"
        "Oh jaldi call kar sakda hai. Phone ready rakh.\n\n"
        "Je busy hai tan *PAUSE* bhej."
    ),
    "marathi": (
        "नमस्कार {name}!\n\n"
        "गेल्या 24 तासांत *1 employer* ने {area} मध्ये {skill} साठी तुमचा नंबर घेतला.\n\n"
        "ते लवकरच call करू शकतात. कृपया phone तयार ठेवा.\n\n"
        "जर व्यस्त असाल तर *PAUSE* पाठवा."
    ),
}

WORKER_LEAD_DIGEST_MULTI = {
    "hindi": (
        "{name} जी, नमस्ते!\n\n"
        "पिछले 24 घंटे में *{count} employers* ने आपका नंबर लिया है। Employers {areas} में {skill} ढूंढ रहे थे।\n\n"
        "कुछ जल्दी call कर सकते हैं। कृपया phone ready रखें।\n\n"
        "अगर आप busy हैं तो *PAUSE* भेजें।"
    ),
    "english": (
        "Hi {name}!\n\n"
        "In the last 24 hours, *{count} employers* picked up your number. They were looking for {skill} in {areas}.\n\n"
        "Some may call soon. Please keep your phone ready.\n\n"
        "If you're busy, send *PAUSE*."
    ),
    "hinglish": (
        "Namaste {name}!\n\n"
        "Pichhle 24 ghante mein *{count} employers* ne aapka number liya hai. Wo {areas} mein {skill} dhundh rahe the.\n\n"
        "Kuch jaldi call kar sakte hain. Phone ready rakhein.\n\n"
        "Agar busy ho to *PAUSE* bhejein."
    ),
    "punjabi": (
        "Sat Sri Akal {name}!\n\n"
        "Pichhle 24 ghante vich *{count} employers* ne tera number liya hai. Oh {areas} vich {skill} labh rahe si.\n\n"
        "Kuch jaldi call kar sakde ne. Phone ready rakh.\n\n"
        "Je busy hai tan *PAUSE* bhej."
    ),
    "marathi": (
        "नमस्कार {name}!\n\n"
        "गेल्या 24 तासांत *{count} employers* नी तुमचा नंबर घेतला. ते {areas} मध्ये {skill} शोधत होते.\n\n"
        "काहीजण लवकरच call करू शकतात. कृपया phone तयार ठेवा.\n\n"
        "जर व्यस्त असाल तर *PAUSE* पाठवा."
    ),
}

# ─── Employer 24h Follow-Up (Phase 3) ─────────────────────────

EMPLOYER_FOLLOWUP_ASK = {
    "hindi": (
        "नमस्ते! कल आपने {skill} के लिए search ki thi.\n\n"
        "क्या आपको अच्छा worker मिल गया?\n\n"
        "*HA* — हाँ, मिल गया\n"
        "*NAHI* — नहीं, फिर से try करना है\n\n"
        "(आपका feedback हमें help करता है)"
    ),
    "english": (
        "Hi! Yesterday you searched for a {skill}.\n\n"
        "Did you find a good worker?\n\n"
        "*HA* — Yes, found one\n"
        "*NAHI* — No, need to try again\n\n"
        "(Your feedback helps us improve)"
    ),
    "hinglish": (
        "Namaste! Kal aapne {skill} ke liye search ki thi.\n\n"
        "Kya aapko accha worker mil gaya?\n\n"
        "*HA* — Haan, mil gaya\n"
        "*NAHI* — Nahi, phir se try karna hai\n\n"
        "(Aapka feedback humein help karta hai)"
    ),
    "punjabi": (
        "Sat Sri Akal! Kal tune {skill} layi search ki si.\n\n"
        "Ki tenu accha worker mil gaya?\n\n"
        "*HA* — Haan, mil gaya\n"
        "*NAHI* — Nahi, phir try karna hai\n\n"
        "(Tera feedback saanu help karda hai)"
    ),
    "marathi": (
        "नमस्कार! काल तुम्ही {skill} साठी search केले होते.\n\n"
        "तुम्हाला चांगला worker मिळाला का?\n\n"
        "*HA* — हो, मिळाला\n"
        "*NAHI* — नाही, पुन्हा try करायचे आहे\n\n"
        "(तुमचा feedback आम्हाला मदत करतो)"
    ),
}

EMPLOYER_FOLLOWUP_POSITIVE_REPLY = {
    "hindi": (
        "बहुत बढ़िया! यह सुनकर खुशी हुई।\n\n"
        "जब भी आपको कोई और worker चाहिए, हमें *HI* भेज दें।\n\n"
        "Thank you! 🙏"
    ),
    "english": (
        "Wonderful! Glad to hear that.\n\n"
        "Whenever you need another worker, just send us *HI*.\n\n"
        "Thank you! 🙏"
    ),
    "hinglish": (
        "Bahut badhiya! Yeh sunke khushi hui.\n\n"
        "Jab bhi aur koi worker chahiye, humein *HI* bhej dena.\n\n"
        "Thank you! 🙏"
    ),
    "punjabi": (
        "Bahut badhiya! Eh sun ke khushi hoi.\n\n"
        "Jad vi hor koi worker chahida hove, saanu *HI* bhej deo.\n\n"
        "Shukriya! 🙏"
    ),
    "marathi": (
        "खूप छान! हे ऐकून आनंद झाला.\n\n"
        "जेव्हाही आणखी एखाद्या worker ची गरज असेल, आम्हाला *HI* पाठवा.\n\n"
        "धन्यवाद! 🙏"
    ),
}

EMPLOYER_FOLLOWUP_RETRY_REPLY = {
    "hindi": (
        "माफ कीजिए, अच्छा match नहीं मिला।\n\n"
        "हम आपको एक *free re-search* दे रहे हैं। "
        "नया area या skill try करना है?\n\n"
        "बस बता दो क्या चाहिए — जैसे \"plumber in Sector 22\""
    ),
    "english": (
        "Sorry the match wasn't good.\n\n"
        "We're giving you a *free re-search*. "
        "Want to try a different area or skill?\n\n"
        "Just tell me what you need — like \"plumber in Sector 22\""
    ),
    "hinglish": (
        "Sorry match accha nahi raha.\n\n"
        "Hum aapko ek *free re-search* de rahe hain. "
        "Naya area ya skill try karna hai?\n\n"
        "Bas bata do kya chahiye — jaise \"plumber in Sector 22\""
    ),
    "punjabi": (
        "Maafi, accha match nahi mila.\n\n"
        "Assi tenu ik *free re-search* de rahe haan. "
        "Naya area ya skill try karna hai?\n\n"
        "Bas dasso ki chahida hai — jaise \"plumber in Sector 22\""
    ),
    "marathi": (
        "माफ करा, चांगला match मिळाला नाही.\n\n"
        "आम्ही तुम्हाला एक *free re-search* देत आहोत. "
        "वेगळ्या area किंवा skill ने try करायचे का?\n\n"
        "फक्त सांगा काय हवे आहे — जसे \"plumber in Sector 22\""
    ),
}

# NOTE: the old PROCESSING_SEARCH / PROCESSING_VOICE_NOTE filler messages
# were replaced by WhatsApp's native typing indicator (send_typing) — the
# bot no longer sends "wait, searching…" texts.

# ─── Employer Report (worker-side safety) ─────────────────────

REPORT_PICK_EMPLOYER = {
    "hindi": (
        "किसको report करना है? Recent employers jinhe aapka number mila:\n\n"
        "{options}\n\n"
        "Number bhejo (jaise 1), ya us aadmi ka poora phone number bhejo.\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "english": (
        "Who do you want to report? Recent employers who got your number:\n\n"
        "{options}\n\n"
        "Send the list number (e.g. 1), or paste their full phone number.\n"
        "Want to cancel? Send *NAHI*."
    ),
    "hinglish": (
        "Kisko report karna hai? Recent employers jinhe aapka number mila:\n\n"
        "{options}\n\n"
        "Number bhejo (jaise 1), ya us aadmi ka poora phone number bhejo.\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "punjabi": (
        "Kihnu report karna hai? Recent employers jinna nu tera number milya:\n\n"
        "{options}\n\n"
        "Number bhejo (jaise 1), ya ohde da poora phone number bhejo.\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "marathi": (
        "कोणाला report करायचे? अलीकडचे employers ज्यांना तुमचा नंबर मिळाला:\n\n"
        "{options}\n\n"
        "यादीतील नंबर पाठवा (उदा. 1), किंवा त्यांचा पूर्ण phone नंबर पाठवा.\n"
        "रद्द करायचे? *NAHI* पाठवा."
    ),
}

REPORT_NO_LEADS = {
    "hindi": (
        "Recent employers ki list nahi mili.\n"
        "Jisko report karna hai uska poora phone number bhejo "
        "(call aane wala number), ya *NAHI* bhejo cancel karne ke liye."
    ),
    "english": (
        "No recent employers found on your profile.\n"
        "Send the full phone number of the person you want to report "
        "(the number that called you), or send *NAHI* to cancel."
    ),
    "hinglish": (
        "Recent employers ki list nahi mili.\n"
        "Jisko report karna hai uska poora phone number bhejo "
        "(call aane wala number), ya *NAHI* bhejo cancel karne ke liye."
    ),
    "punjabi": (
        "Recent employers di list nahi mili.\n"
        "Jihnu report karna hai ohda poora phone number bhejo "
        "(call aun wala number), ya *NAHI* bhejo cancel karan layi."
    ),
    "marathi": (
        "अलीकडच्या employers ची यादी मिळाली नाही.\n"
        "ज्याला report करायचे त्याचा पूर्ण phone नंबर पाठवा "
        "(call आलेला नंबर), किंवा रद्द करण्यासाठी *NAHI* पाठवा."
    ),
}

REPORT_ASK_REASON = {
    "hindi": (
        "क्या हुआ? Thoda batao (galat baat, dhamki, paise nahi diye, etc.)\n\n"
        "Ya *SKIP* bhejo bina bataye report karne ke liye."
    ),
    "english": (
        "What happened? Tell us briefly (misbehaviour, threats, unpaid work, etc.)\n\n"
        "Or send *SKIP* to report without details."
    ),
    "hinglish": (
        "Kya hua? Thoda batao (galat baat, dhamki, paise nahi diye, etc.)\n\n"
        "Ya *SKIP* bhejo bina bataye report karne ke liye."
    ),
    "punjabi": (
        "Ki hoya? Thoda dasso (galat gall, dhamki, paise nahi ditte, etc.)\n\n"
        "Ya *SKIP* bhejo bina dasse report karan layi."
    ),
    "marathi": (
        "काय झाले? थोडक्यात सांगा (गैरवर्तन, धमकी, पैसे दिले नाहीत, इ.)\n\n"
        "किंवा तपशीलाशिवाय report करण्यासाठी *SKIP* पाठवा."
    ),
}

REPORT_SAVED = {
    "hindi": (
        "✅ Report darj ho gayi. Hamari team dekhegi.\n"
        "Baar-baar report hone wale employers ko service band kar di jaati hai.\n\n"
        "Aapki himmat ke liye dhanyavaad. 🙏"
    ),
    "english": (
        "✅ Report recorded. Our team will review it.\n"
        "Employers reported repeatedly lose access to the service.\n\n"
        "Thank you for speaking up. 🙏"
    ),
    "hinglish": (
        "✅ Report darj ho gayi. Hamari team dekhegi.\n"
        "Baar-baar report hone wale employers ko service band kar di jaati hai.\n\n"
        "Aapki himmat ke liye dhanyavaad. 🙏"
    ),
    "punjabi": (
        "✅ Report darj ho gayi. Saadi team dekhegi.\n"
        "Vaar-vaar report hon wale employers di service band kar ditti jaandi hai.\n\n"
        "Teri himmat layi dhanyavaad. 🙏"
    ),
    "marathi": (
        "✅ Report नोंदवली गेली. आमची team पाहील.\n"
        "वारंवार report होणाऱ्या employers ची service बंद केली जाते.\n\n"
        "तुमच्या धाडसाबद्दल धन्यवाद. 🙏"
    ),
}

REPORT_CANCELLED = {
    "hindi": "ठीक है, report cancel. *HI* bhejo menu ke liye.",
    "english": "Okay, report cancelled. Send *HI* for the menu.",
    "hinglish": "Theek hai, report cancel. *HI* bhejo menu ke liye.",
    "punjabi": "Theek hai, report cancel. *HI* bhejo menu layi.",
    "marathi": "ठीक आहे, report रद्द. Menu साठी *HI* पाठवा.",
}

EMPLOYER_BLOCKED = {
    "hindi": (
        "माफ कीजिए, यह service अभी आपके number के लिए उपलब्ध नहीं है।\n"
        "अगर आपको लगता है कि यह गलती है, तो humein contact karein."
    ),
    "english": (
        "Sorry, this service is currently not available for your number.\n"
        "If you believe this is a mistake, please contact us."
    ),
    "hinglish": (
        "Maaf kijiye, yeh service abhi aapke number ke liye uplabdh nahi hai.\n"
        "Agar aapko lagta hai ki yeh galti hai, to humein contact karein."
    ),
    "punjabi": (
        "Maafi, eh service hun tere number layi uplabdh nahi hai.\n"
        "Je tenu lagda hai ki eh galti hai, tan saanu contact karo."
    ),
    "marathi": (
        "माफ करा, ही service सध्या तुमच्या नंबरसाठी उपलब्ध नाही.\n"
        "जर तुम्हाला वाटत असेल की ही चूक आहे, तर आमच्याशी संपर्क साधा."
    ),
}

# ─── Worker Media (photo + voice intro) ───────────────────────

WORKER_MEDIA_ASK = {
    "hindi": (
        "एक और चीज़ (optional):\n\n"
        "अपनी *photo* भेजो, या 20-second का *voice note* भेजो — "
        "\"नमस्ते, मैं ___ हूँ, मैं ___ का काम करता/करती हूँ\"\n\n"
        "इससे employers को भरोसा होता है और ज़्यादा काम मिलता है।\n\n"
        "नहीं भेजना? *SKIP* भेजो।"
    ),
    "english": (
        "One more thing (optional):\n\n"
        "Send your *photo*, or a 20-second *voice note* — "
        "\"Hi, I'm ___, I do ___ work\"\n\n"
        "This builds trust with employers and gets you more work.\n\n"
        "Don't want to? Send *SKIP*."
    ),
    "hinglish": (
        "Ek aur cheez (optional):\n\n"
        "Apni *photo* bhejo, ya 20-second ka *voice note* bhejo — "
        "\"Namaste, main ___ hoon, main ___ ka kaam karta/karti hoon\"\n\n"
        "Isse employers ko bharosa hota hai aur zyada kaam milta hai.\n\n"
        "Nahi bhejna? *SKIP* bhejo."
    ),
    "punjabi": (
        "Ik hor cheez (optional):\n\n"
        "Apni *photo* bhejo, ya 20-second da *voice note* bhejo — "
        "\"Sat Sri Akal, main ___ haan, main ___ da kaam karda/kardi haan\"\n\n"
        "Isse employers nu bharosa hunda hai te zyada kaam milda hai.\n\n"
        "Nahi bhejna? *SKIP* bhejo."
    ),
    "marathi": (
        "आणखी एक गोष्ट (ऐच्छिक):\n\n"
        "तुमचा *photo* पाठवा, किंवा 20-second ची *voice note* पाठवा — "
        "\"नमस्कार, मी ___ आहे, मी ___ चे काम करतो/करते\"\n\n"
        "यामुळे employers चा विश्वास वाढतो आणि जास्त काम मिळते.\n\n"
        "नको असेल तर *SKIP* पाठवा."
    ),
}

WORKER_MEDIA_PHOTO_SAVED = {
    "hindi": "✅ Photo save ho gayi! Voice note bhi bhej sakte ho, ya *SKIP* bhejo.",
    "english": "✅ Photo saved! You can also send a voice note, or send *SKIP*.",
    "hinglish": "✅ Photo save ho gayi! Voice note bhi bhej sakte ho, ya *SKIP* bhejo.",
    "punjabi": "✅ Photo save ho gayi! Voice note vi bhej sakde ho, ya *SKIP* bhejo.",
    "marathi": "✅ Photo save झाला! Voice note पण पाठवू शकता, किंवा *SKIP* पाठवा.",
}

WORKER_MEDIA_VOICE_SAVED = {
    "hindi": "✅ Voice intro save ho gaya! Photo bhi bhej sakte ho, ya *SKIP* bhejo.",
    "english": "✅ Voice intro saved! You can also send a photo, or send *SKIP*.",
    "hinglish": "✅ Voice intro save ho gaya! Photo bhi bhej sakte ho, ya *SKIP* bhejo.",
    "punjabi": "✅ Voice intro save ho gaya! Photo vi bhej sakde ho, ya *SKIP* bhejo.",
    "marathi": "✅ Voice intro save झाला! Photo पण पाठवू शकता, किंवा *SKIP* पाठवा.",
}

WORKER_MEDIA_DONE = {
    "hindi": "Ho gaya! Aapki profile taiyaar hai. *HI* bhejo menu ke liye.",
    "english": "Done! Your profile is ready. Send *HI* for the menu.",
    "hinglish": "Ho gaya! Aapki profile taiyaar hai. *HI* bhejo menu ke liye.",
    "punjabi": "Ho gaya! Teri profile taiyaar hai. *HI* bhejo menu layi.",
    "marathi": "झाले! तुमची profile तयार आहे. Menu साठी *HI* पाठवा.",
}

# ─── Worker Approval (admin review gate) ──────────────────────

WORKER_PENDING_REVIEW = {
    "hindi": (
        "\n\nआपकी प्रोफ़ाइल अभी review में है। Approve होते ही आपको "
        "message मिलेगा — उसके बाद employers आपको search में देख पाएंगे।"
    ),
    "english": (
        "\n\nYour profile is under review. You'll get a message as soon "
        "as it's approved — then employers can find you in search."
    ),
    "hinglish": (
        "\n\nAapki profile abhi review mein hai. Approve hote hi aapko "
        "message milega — uske baad employers aapko search mein dekh payenge."
    ),
    "punjabi": (
        "\n\nTeri profile hun review vich hai. Approve hunde hi tenu "
        "message milega — uske baad employers tenu search vich dekh sakange."
    ),
    "marathi": (
        "\n\nतुमची profile सध्या review मध्ये आहे. Approve होताच तुम्हाला "
        "message येईल — त्यानंतर employers तुम्हाला search मध्ये पाहू शकतील."
    ),
}

WORKER_APPROVED_NOTIFY = {
    "hindi": (
        "आपकी प्रोफ़ाइल approve हो गई! ✅\n\n"
        "अब जब भी आपके area में कोई आपका काम ढूंढेगा, उन्हें आपका "
        "नंबर मिलेगा। Phone ready रखें। 🙏"
    ),
    "english": (
        "Your profile has been approved! ✅\n\n"
        "From now on, whenever someone in your area searches for your "
        "work, they'll get your number. Keep your phone ready. 🙏"
    ),
    "hinglish": (
        "Aapki profile approve ho gayi! ✅\n\n"
        "Ab jab bhi aapke area mein koi aapka kaam dhundhega, unhe aapka "
        "number milega. Phone ready rakhein. 🙏"
    ),
    "punjabi": (
        "Teri profile approve ho gayi! ✅\n\n"
        "Hun jad vi tere area vich koi tera kaam labhega, unna nu tera "
        "number milega. Phone ready rakh. 🙏"
    ),
    "marathi": (
        "तुमची profile approve झाली! ✅\n\n"
        "आता जेव्हाही तुमच्या भागात कोणी तुमचे काम शोधेल, त्यांना तुमचा "
        "नंबर मिळेल. Phone तयार ठेवा. 🙏"
    ),
}

WORKER_REJECTED_NOTIFY = {
    "hindi": (
        "माफ कीजिए, आपकी प्रोफ़ाइल approve नहीं हो पाई. ❌\n\n"
        "जानकारी अधूरी या गलत लग रही थी। *UPDATE* भेजकर सही जानकारी "
        "के साथ दोबारा try करें।"
    ),
    "english": (
        "Sorry, your profile couldn't be approved. ❌\n\n"
        "The details looked incomplete or incorrect. Send *UPDATE* to "
        "try again with correct information."
    ),
    "hinglish": (
        "Maaf kijiye, aapki profile approve nahi ho payi. ❌\n\n"
        "Jaankari adhoori ya galat lag rahi thi. *UPDATE* bhejkar sahi "
        "jaankari ke saath dobara try karein."
    ),
    "punjabi": (
        "Maafi, teri profile approve nahi ho payi. ❌\n\n"
        "Jaankari adhoori ya galat lag rahi si. *UPDATE* bhej ke sahi "
        "jaankari naal dobara try karo."
    ),
    "marathi": (
        "माफ करा, तुमची profile approve होऊ शकली नाही. ❌\n\n"
        "माहिती अपूर्ण किंवा चुकीची वाटली. *UPDATE* पाठवून योग्य "
        "माहितीसह पुन्हा try करा."
    ),
}

# ─── Media Replace Confirmation + Limits ───────────────────────

WORKER_PHOTO_REPLACE_CONFIRM = {
    "hindi": "आपकी एक photo पहले से है। नई photo से बदल दें?\n*HA* — बदलो\n*NAHI* — पुरानी रहने दो",
    "english": "You already have a photo. Replace it with this new one?\n*HA* — replace\n*NAHI* — keep the old one",
    "hinglish": "Aapki ek photo pehle se hai. Nayi photo se badal dein?\n*HA* — badlo\n*NAHI* — purani rehne do",
    "punjabi": "Teri ik photo pehla ton hai. Nayi photo naal badal deyiye?\n*HA* — badlo\n*NAHI* — purani rehn deo",
    "marathi": "तुमचा एक photo आधीच आहे. नवीन photo ने बदलायचा?\n*HA* — बदला\n*NAHI* — जुना राहू द्या",
}

WORKER_VOICE_REPLACE_CONFIRM = {
    "hindi": "आपका एक voice intro पहले से है। नए से बदल दें?\n*HA* — बदलो\n*NAHI* — पुराना रहने दो",
    "english": "You already have a voice intro. Replace it with this new one?\n*HA* — replace\n*NAHI* — keep the old one",
    "hinglish": "Aapka ek voice intro pehle se hai. Naye se badal dein?\n*HA* — badlo\n*NAHI* — purana rehne do",
    "punjabi": "Tera ik voice intro pehla ton hai. Naye naal badal deyiye?\n*HA* — badlo\n*NAHI* — purana rehn deo",
    "marathi": "तुमचा एक voice intro आधीच आहे. नवीन ने बदलायचा?\n*HA* — बदला\n*NAHI* — जुना राहू द्या",
}

WORKER_MEDIA_KEPT_OLD = {
    "hindi": "ठीक है, पुरानी ही रहेगी। 🙏",
    "english": "Okay, keeping the old one. 🙏",
    "hinglish": "Theek hai, purani hi rahegi. 🙏",
    "punjabi": "Theek hai, purani hi rahegi. 🙏",
    "marathi": "ठीक आहे, जुनाच राहील. 🙏",
}

WORKER_MEDIA_LIMIT = {
    "hindi": (
        "आज के लिए photo/voice uploads की limit ho gayi. "
        "कल दोबारा try करें। 🙏"
    ),
    "english": (
        "You've reached today's photo/voice upload limit. "
        "Please try again tomorrow. 🙏"
    ),
    "hinglish": (
        "Aaj ke liye photo/voice uploads ki limit ho gayi. "
        "Kal dobara try karein. 🙏"
    ),
    "punjabi": (
        "Ajj layi photo/voice uploads di limit ho gayi. "
        "Kal dobara try karo. 🙏"
    ),
    "marathi": (
        "आजसाठी photo/voice uploads ची limit झाली. "
        "उद्या पुन्हा try करा. 🙏"
    ),
}

# ─── Worker Verification (trusted badge) ──────────────────────

VERIFY_ASK_ID = {
    "hindi": (
        "*Verified badge* ke liye:\n\n"
        "Apne kisi ek ID ki *saaf photo* bhejo:\n"
        "• Aadhaar card\n• Voter ID\n• Driving licence\n\n"
        "Aapki ID sirf hamari team dekhegi — kisi employer ko nahi "
        "dikhai jayegi. Verified hone ke baad aapko ✅ badge milega aur "
        "search mein upar dikhoge.\n\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "english": (
        "To get your *Verified badge*:\n\n"
        "Send a *clear photo* of one ID:\n"
        "• Aadhaar card\n• Voter ID\n• Driving licence\n\n"
        "Only our team sees your ID — it is never shown to employers. "
        "Once verified you get the ✅ badge and rank higher in searches.\n\n"
        "Want to cancel? Send *NAHI*."
    ),
    "hinglish": (
        "*Verified badge* ke liye:\n\n"
        "Apne kisi ek ID ki *saaf photo* bhejo:\n"
        "• Aadhaar card\n• Voter ID\n• Driving licence\n\n"
        "Aapki ID sirf hamari team dekhegi — kisi employer ko nahi "
        "dikhai jayegi. Verified hone ke baad aapko ✅ badge milega aur "
        "search mein upar dikhoge.\n\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "punjabi": (
        "*Verified badge* layi:\n\n"
        "Apne kise ik ID di *saaf photo* bhejo:\n"
        "• Aadhaar card\n• Voter ID\n• Driving licence\n\n"
        "Teri ID sirf saadi team dekhegi — kise employer nu nahi "
        "dikhai javegi. Verified hon ton baad tenu ✅ badge milega te "
        "search vich upar dikhega.\n\n"
        "Cancel karna hai? *NAHI* bhejo."
    ),
    "marathi": (
        "*Verified badge* साठी:\n\n"
        "तुमच्या एका ID ची *स्पष्ट photo* पाठवा:\n"
        "• Aadhaar card\n• Voter ID\n• Driving licence\n\n"
        "तुमची ID फक्त आमची team पाहील — कोणत्याही employer ला "
        "दाखवली जाणार नाही. Verified झाल्यावर तुम्हाला ✅ badge मिळेल "
        "आणि search मध्ये वर दिसाल.\n\n"
        "रद्द करायचे? *NAHI* पाठवा."
    ),
}

VERIFY_RECEIVED = {
    "hindi": (
        "✅ ID mil gayi! Hamari team 1-2 din mein check karegi.\n"
        "Verified hote hi aapko message aa jayega. 🙏"
    ),
    "english": (
        "✅ ID received! Our team will check it within 1-2 days.\n"
        "You'll get a message as soon as you're verified. 🙏"
    ),
    "hinglish": (
        "✅ ID mil gayi! Hamari team 1-2 din mein check karegi.\n"
        "Verified hote hi aapko message aa jayega. 🙏"
    ),
    "punjabi": (
        "✅ ID mil gayi! Saadi team 1-2 din vich check karegi.\n"
        "Verified hunde hi tenu message aa javega. 🙏"
    ),
    "marathi": (
        "✅ ID मिळाली! आमची team 1-2 दिवसांत check करेल.\n"
        "Verified होताच तुम्हाला message येईल. 🙏"
    ),
}

VERIFY_ALREADY_VERIFIED = {
    "hindi": "✅ Aap pehle se hi verified ho! Badge aapki profile par hai.",
    "english": "✅ You're already verified! The badge is on your profile.",
    "hinglish": "✅ Aap pehle se hi verified ho! Badge aapki profile par hai.",
    "punjabi": "✅ Tu pehla ton hi verified hai! Badge teri profile te hai.",
    "marathi": "✅ तुम्ही आधीच verified आहात! Badge तुमच्या profile वर आहे.",
}

VERIFY_ALREADY_PENDING = {
    "hindi": "Aapki ID check ho rahi hai. 1-2 din mein result aa jayega.",
    "english": "Your ID is being checked. You'll hear back in 1-2 days.",
    "hinglish": "Aapki ID check ho rahi hai. 1-2 din mein result aa jayega.",
    "punjabi": "Teri ID check ho rahi hai. 1-2 din vich result aa javega.",
    "marathi": "तुमची ID check होत आहे. 1-2 दिवसांत result येईल.",
}

VERIFY_NEED_IMAGE = {
    "hindi": "ID ki *photo* bhejo (image), ya *NAHI* bhejo cancel karne ke liye.",
    "english": "Please send a *photo* of your ID (image), or send *NAHI* to cancel.",
    "hinglish": "ID ki *photo* bhejo (image), ya *NAHI* bhejo cancel karne ke liye.",
    "punjabi": "ID di *photo* bhejo (image), ya *NAHI* bhejo cancel karan layi.",
    "marathi": "ID ची *photo* पाठवा (image), किंवा रद्द करण्यासाठी *NAHI* पाठवा.",
}

VERIFY_APPROVED_NOTIFY = {
    "hindi": (
        "Mubarak ho! Aap ab *NaukriSaathi Verified* ✅ ho!\n\n"
        "Ab aap search results mein upar dikhoge aur woh employers bhi "
        "aapko dekh payenge jo sirf verified workers chahte hain."
    ),
    "english": (
        "Congratulations! You are now *NaukriSaathi Verified* ✅!\n\n"
        "You'll now rank higher in search results, and employers who ask "
        "for verified workers only will be able to find you."
    ),
    "hinglish": (
        "Mubarak ho! Aap ab *NaukriSaathi Verified* ✅ ho!\n\n"
        "Ab aap search results mein upar dikhoge aur woh employers bhi "
        "aapko dekh payenge jo sirf verified workers chahte hain."
    ),
    "punjabi": (
        "Vadhaiyan! Tu hun *NaukriSaathi Verified* ✅ hai!\n\n"
        "Hun tu search results vich upar dikhega te oh employers vi tenu "
        "labh sakde ne jo sirf verified workers chahunde ne."
    ),
    "marathi": (
        "अभिनंदन! तुम्ही आता *NaukriSaathi Verified* ✅ आहात!\n\n"
        "आता तुम्ही search results मध्ये वर दिसाल आणि जे employers फक्त "
        "verified workers मागतात तेही तुम्हाला शोधू शकतील."
    ),
}

VERIFY_REJECTED_NOTIFY = {
    "hindi": (
        "Maaf kijiye, aapki ID verify nahi ho payi.\n"
        "Photo saaf nahi thi ya details match nahi hui.\n\n"
        "*VERIFY* bhejo dobara try karne ke liye — saaf roshni mein "
        "photo lena."
    ),
    "english": (
        "Sorry, we couldn't verify your ID.\n"
        "The photo wasn't clear or the details didn't match.\n\n"
        "Send *VERIFY* to try again — take the photo in good light."
    ),
    "hinglish": (
        "Maaf kijiye, aapki ID verify nahi ho payi.\n"
        "Photo saaf nahi thi ya details match nahi hui.\n\n"
        "*VERIFY* bhejo dobara try karne ke liye — saaf roshni mein "
        "photo lena."
    ),
    "punjabi": (
        "Maafi, teri ID verify nahi ho payi.\n"
        "Photo saaf nahi si ya details match nahi hoi.\n\n"
        "*VERIFY* bhejo dobara try karan layi — changi roshni vich "
        "photo khichna."
    ),
    "marathi": (
        "माफ करा, तुमची ID verify होऊ शकली नाही.\n"
        "Photo स्पष्ट नव्हती किंवा details जुळल्या नाहीत.\n\n"
        "पुन्हा try करण्यासाठी *VERIFY* पाठवा — चांगल्या प्रकाशात "
        "photo काढा."
    ),
}

# ─── Notify-Me Fulfillment ────────────────────────────────────

NOTIFY_WORKER_JOINED = {
    "hindi": (
        "Khushkhabri! Aapne {area} mein *{skill}* ke liye poochha tha — "
        "ab ek {skill} register ho gaya hai!\n\n"
        "*HI* bhejo aur search karo unka number paane ke liye."
    ),
    "english": (
        "Good news! You asked about a *{skill}* in {area} — "
        "one has now registered!\n\n"
        "Send *HI* and search to get their number."
    ),
    "hinglish": (
        "Khushkhabri! Aapne {area} mein *{skill}* ke liye poochha tha — "
        "ab ek {skill} register ho gaya hai!\n\n"
        "*HI* bhejo aur search karo unka number paane ke liye."
    ),
    "punjabi": (
        "Khushkhabri! Tu {area} vich *{skill}* layi poochhya si — "
        "hun ik {skill} register ho gaya hai!\n\n"
        "*HI* bhejo te search karo unna da number laen layi."
    ),
    "marathi": (
        "आनंदाची बातमी! तुम्ही {area} मध्ये *{skill}* बद्दल विचारले होते — "
        "आता एक {skill} नोंदणीकृत झाला आहे!\n\n"
        "*HI* पाठवा आणि त्यांचा नंबर मिळवण्यासाठी search करा."
    ),
}

# ─── Worker Ratings (collected in 24h follow-up) ──────────────

RATE_PICK_WORKER = {
    "hindi": (
        "Badhiya! Kaunsa worker aapke kaam aaya?\n\n"
        "{worker_list}\n\n"
        "Number bhejo (jaise 1) — ya *SKIP* agar nahi batana."
    ),
    "english": (
        "Great! Which worker did you hire?\n\n"
        "{worker_list}\n\n"
        "Send the number (e.g. 1) — or *SKIP* if you'd rather not say."
    ),
    "hinglish": (
        "Badhiya! Kaunsa worker aapke kaam aaya?\n\n"
        "{worker_list}\n\n"
        "Number bhejo (jaise 1) — ya *SKIP* agar nahi batana."
    ),
    "punjabi": (
        "Badhiya! Kehda worker tere kaam aaya?\n\n"
        "{worker_list}\n\n"
        "Number bhejo (jaise 1) — ya *SKIP* je nahi dassna."
    ),
    "marathi": (
        "छान! कोणता worker तुमच्या कामी आला?\n\n"
        "{worker_list}\n\n"
        "नंबर पाठवा (उदा. 1) — किंवा सांगायचे नसेल तर *SKIP*."
    ),
}

RATE_ASK_SCORE = {
    "hindi": (
        "{name} ka kaam kaisa tha?\n\n"
        "1 se 5 mein rating do:\n"
        "5 = bahut badhiya ⭐⭐⭐⭐⭐\n"
        "1 = bahut kharab ⭐"
    ),
    "english": (
        "How was {name}'s work?\n\n"
        "Rate from 1 to 5:\n"
        "5 = excellent ⭐⭐⭐⭐⭐\n"
        "1 = very bad ⭐"
    ),
    "hinglish": (
        "{name} ka kaam kaisa tha?\n\n"
        "1 se 5 mein rating do:\n"
        "5 = bahut badhiya ⭐⭐⭐⭐⭐\n"
        "1 = bahut kharab ⭐"
    ),
    "punjabi": (
        "{name} da kaam kaisa si?\n\n"
        "1 ton 5 vich rating deo:\n"
        "5 = bahut vadiya ⭐⭐⭐⭐⭐\n"
        "1 = bahut mada ⭐"
    ),
    "marathi": (
        "{name} चे काम कसे होते?\n\n"
        "1 ते 5 मध्ये rating द्या:\n"
        "5 = खूप छान ⭐⭐⭐⭐⭐\n"
        "1 = खूप वाईट ⭐"
    ),
}

RATE_THANKS = {
    "hindi": (
        "🙏 Shukriya! Aapki rating se doosre logo ko sahi worker "
        "chunne mein madad milegi.\n\n"
        "Jab bhi koi aur worker chahiye, *HI* bhej dena."
    ),
    "english": (
        "🙏 Thank you! Your rating helps others pick the right worker.\n\n"
        "Whenever you need another worker, just send *HI*."
    ),
    "hinglish": (
        "🙏 Shukriya! Aapki rating se doosre logo ko sahi worker "
        "chunne mein madad milegi.\n\n"
        "Jab bhi koi aur worker chahiye, *HI* bhej dena."
    ),
    "punjabi": (
        "🙏 Shukriya! Teri rating naal doojeyan nu sahi worker "
        "chunan vich madad milegi.\n\n"
        "Jad vi hor koi worker chahida hove, *HI* bhej dena."
    ),
    "marathi": (
        "🙏 धन्यवाद! तुमच्या rating मुळे इतरांना योग्य worker "
        "निवडण्यात मदत होईल.\n\n"
        "जेव्हाही आणखी worker हवा असेल, *HI* पाठवा."
    ),
}

# ─── get_message ──────────────────────────────────────────────

# Fallback chain: if the requested language key is missing from a template,
# try these languages in order before giving up.
_LANG_FALLBACKS: dict[str, list[str]] = {
    "hindi": ["hinglish", "english"],
    "english": ["hinglish", "hindi"],
    "hinglish": ["hindi", "english"],
    "punjabi": ["hinglish", "hindi", "english"],
    "marathi": ["hindi", "hinglish", "english"],
}

_VALID_LANGS = frozenset(_LANG_FALLBACKS.keys())


def get_message(template: dict | str, language: str = "hinglish", **kwargs) -> str:
    """
    Get a message in the user's language with format variables substituted.

    Supports: hindi, english, hinglish, punjabi, marathi.

    If the template does not have a key for the requested language,
    falls back through the _LANG_FALLBACKS chain. If template is a plain
    string (not a dict), returns it as-is with kwargs substituted.
    """
    if isinstance(template, str):
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError):
            return template

    lang = language.lower().strip()
    if lang not in _VALID_LANGS:
        lang = "hinglish"

    # Try requested language first, then fallbacks
    text = template.get(lang)
    if text is None:
        for fallback in _LANG_FALLBACKS.get(lang, []):
            text = template.get(fallback)
            if text is not None:
                break

    # Last resort: first available value
    if text is None:
        text = next(iter(template.values()), "")

    try:
        return text.format(**kwargs)
    except (KeyError, IndexError):
        return text