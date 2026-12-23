"""Everything the agent can say. The AI never writes to a customer.

Each line exists in English, Hinglish, Hindi and Tamil. Because these are fixed
texts, the agent cannot invent a refund, a discount or a delivery time.
"""
from datetime import date

LANGS = ("en", "hinglish", "hi", "ta")
_DAYS = {
    "en": "Mon Tue Wed Thu Fri Sat Sun".split(),
    "hinglish": "Mon Tue Wed Thu Fri Sat Sun".split(),
    "hi": "सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split(),
    "ta": "திங்கள் செவ்வாய் புதன் வியாழன் வெள்ளி சனி ஞாயிறு".split(),
}
_MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "ta": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split(),
}
_SLOT = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}


def day_text(d: date, lang):
    months = _MONTHS.get(lang, _MONTHS["en"])
    return f"{_DAYS[lang][d.weekday()]} {d.day} {months[d.month - 1]}"


def slot_text(slot, lang):
    return _SLOT[lang][slot]


T = {
    # -- opening messages, one per failure reason --------------------------
    "hello": {
        "en": "Hi {name}, this is Dellivery about your {brand} order ({item}, ₹{amount}).",
        "hinglish": "Namaste {name}, main Dellivery se, aapke {brand} order ke baare mein ({item}, ₹{amount}).",
        "hi": "नमस्ते {name}, मैं Dellivery से, आपके {brand} ऑर्डर ({item}, ₹{amount}) के बारे में।",
        "ta": "வணக்கம் {name}, Dellivery-இலிருந்து உங்கள் {brand} ஆர்டர் ({item}, ₹{amount}) பற்றி.",
    },
    "hello_formal": {                                      # for brands that set tone = formal
        "en": "Dear {name}, this is a message from Dellivery regarding your {brand} order ({item}, ₹{amount}).",
        "hinglish": "Aadarniya {name} ji, ye sandesh Dellivery ki taraf se aapke {brand} order ({item}, ₹{amount}) ke vishay mein hai.",
        "hi": "आदरणीय {name} जी, यह संदेश Dellivery की ओर से आपके {brand} ऑर्डर ({item}, ₹{amount}) के विषय में है।",
        "ta": "மதிப்பிற்குரிய {name}, உங்கள் {brand} ஆர்டர் ({item}, ₹{amount}) தொடர்பாக Dellivery-இன் செய்தி.",
    },
    "open_CUSTOMER_NOT_REACHABLE": {
        "en": "We tried to deliver it but couldn't reach you. Which day should we come again, and morning, afternoon or evening?",
        "hinglish": "Humne delivery try ki par aapse contact nahi ho paya. Kis din dobara aayein, aur subah, dopahar ya shaam?",
        "hi": "हमने डिलीवरी की कोशिश की पर आपसे संपर्क नहीं हो पाया। किस दिन दोबारा आएँ, और सुबह, दोपहर या शाम?",
        "ta": "டெலிவரி செய்ய முயன்றோம், ஆனால் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. எந்த நாள் மீண்டும் வரலாம், காலை, மதியம் அல்லது மாலை?",
    },
    "open_FUTURE_DELIVERY_REQUESTED": {
        "en": "You asked us to come later. Which day suits you, and morning, afternoon or evening?",
        "hinglish": "Aapne baad mein aane ko kaha tha. Kaunsa din theek rahega, aur subah, dopahar ya shaam?",
        "hi": "आपने बाद में आने को कहा था। कौन सा दिन ठीक रहेगा, और सुबह, दोपहर या शाम?",
        "ta": "பிறகு வரச் சொன்னீர்கள். எந்த நாள் வசதி, காலை, மதியம் அல்லது மாலை?",
    },
    "open_ADDRESS_ISSUE": {
        "en": "Our courier couldn't find your address. Please send the house number and street, a nearby landmark, and the 6-digit pincode.",
        "hinglish": "Courier ko aapka address nahi mila. Please ghar ka number aur gali, paas ka landmark, aur 6 digit ka pincode bhej dijiye.",
        "hi": "कूरियर को आपका पता नहीं मिला। कृपया मकान नंबर और गली, पास का लैंडमार्क, और 6 अंकों का पिनकोड भेज दीजिए।",
        "ta": "கூரியருக்கு உங்கள் முகவரி கிடைக்கவில்லை. வீட்டு எண் மற்றும் தெரு, அருகிலுள்ள அடையாளம், 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    },
    "open_COD_NOT_READY": {
        "en": "The cash wasn't ready last time. Would you like to pay online instead, or should we come again on another day for cash?",
        "hinglish": "Pichhli baar cash ready nahi tha. Online pay karna chahenge, ya cash ke liye kisi aur din aayein?",
        "hi": "पिछली बार नकद तैयार नहीं था। ऑनलाइन भुगतान करना चाहेंगे, या नकद के लिए किसी और दिन आएँ?",
        "ta": "கடந்த முறை பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்துகிறீர்களா, அல்லது பணத்திற்காக வேறு நாள் வரலாமா?",
    },
    "open_CUSTOMER_REFUSED": {
        "en": "It was not accepted at the door. Do you still want it? If yes, tell us a day and time. If not, we can return it.",
        "hinglish": "Delivery ke time order liya nahi gaya. Kya aapko ye chahiye? Haan to din aur time batayein, nahi to hum wapas bhej denge.",
        "hi": "डिलीवरी के समय ऑर्डर लिया नहीं गया। क्या आपको यह चाहिए? हाँ तो दिन और समय बताइए, नहीं तो हम इसे वापस भेज देंगे।",
        "ta": "டெலிவரியின் போது ஆர்டர் ஏற்கப்படவில்லை. இது வேண்டுமா? ஆம் என்றால் நாள், நேரம் சொல்லுங்கள். இல்லை என்றால் திருப்பி அனுப்புகிறோம்.",
    },
    "stop_hint": {
        "en": "Reply STOP if you don't want messages.",
        "hinglish": "Messages nahi chahiye to STOP likhein.",
        "hi": "संदेश नहीं चाहिए तो STOP लिखें।",
        "ta": "செய்திகள் வேண்டாம் என்றால் STOP என அனுப்புங்கள்.",
    },
    # -- asking for what is missing ----------------------------------------
    "ask_day_slot": {
        "en": "Which day should we come, and morning, afternoon or evening? We can come up to {last}, except Sunday.",
        "hinglish": "Kis din aayein, aur subah, dopahar ya shaam? Hum {last} tak aa sakte hain, Sunday chhod kar.",
        "hi": "किस दिन आएँ, और सुबह, दोपहर या शाम? हम {last} तक आ सकते हैं, रविवार छोड़कर।",
        "ta": "எந்த நாள் வரலாம், காலை, மதியம் அல்லது மாலை? {last} வரை வரலாம், ஞாயிறு தவிர.",
    },
    "no_cash_now": {
        "en": "No problem. You can pay ₹{amount} online, or keep cash ready for another day. The latest we can come is {last}. Which would you like?",
        "hinglish": "Koi baat nahi. Aap ₹{amount} online de sakte hain, ya kisi aur din ke liye cash rakh sakte hain. Hum zyada se zyada {last} tak aa sakte hain. Kya karna chahenge?",
        "hi": "कोई बात नहीं। आप ₹{amount} ऑनलाइन दे सकते हैं, या किसी और दिन के लिए नकद रख सकते हैं। हम ज़्यादा से ज़्यादा {last} तक आ सकते हैं। क्या करना चाहेंगे?",
        "ta": "பரவாயில்லை. ₹{amount} ஆன்லைனில் செலுத்தலாம், அல்லது வேறு நாளுக்கு பணம் தயாராக வைக்கலாம். {last} வரை மட்டுமே வர முடியும். எது வேண்டும்?",
    },
    "wait_limit": {
        "en": "Sorry, we can't hold it longer than {last}. Should we come by then, or send the order back?",
        "hinglish": "Maaf kijiye, hum {last} se zyada nahi rok sakte. Tab tak aa jayein, ya order wapas bhej dein?",
        "hi": "माफ़ कीजिए, हम {last} से ज़्यादा नहीं रोक सकते। तब तक आ जाएँ, या ऑर्डर वापस भेज दें?",
        "ta": "மன்னிக்கவும், {last}-க்கு மேல் வைத்திருக்க முடியாது. அதற்குள் வரலாமா, அல்லது ஆர்டரை திருப்பி அனுப்பவா?",
    },
    "ask_slot": {
        "en": "For {day}, is morning, afternoon or evening best?",
        "hinglish": "{day} ko subah, dopahar ya shaam, kab theek rahega?",
        "hi": "{day} को सुबह, दोपहर या शाम, कब ठीक रहेगा?",
        "ta": "{day} அன்று காலை, மதியம் அல்லது மாலை, எது வசதி?",
    },
    "ask_day": {
        "en": "Which day should we come in the {slot}? We can come up to {last}, except Sunday.",
        "hinglish": "{slot} ko kis din aayein? Hum {last} tak aa sakte hain, Sunday chhod kar.",
        "hi": "{slot} को किस दिन आएँ? हम {last} तक आ सकते हैं, रविवार छोड़कर।",
        "ta": "{slot} நேரத்தில் எந்த நாள் வரலாம்? {last} வரை வரலாம், ஞாயிறு தவிர.",
    },
    "ask_address": {
        "en": "Please send the house number and street, a nearby landmark, and the 6-digit pincode.",
        "hinglish": "Please ghar ka number aur gali, paas ka landmark, aur 6 digit ka pincode bhej dijiye.",
        "hi": "कृपया मकान नंबर और गली, पास का लैंडमार्क, और 6 अंकों का पिनकोड भेज दीजिए।",
        "ta": "வீட்டு எண் மற்றும் தெரு, அருகிலுள்ள அடையாளம், 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    },
    "ask_house": {
        "en": "What is the house or flat number, and the street?",
        "hinglish": "Ghar ya flat ka number aur gali kya hai?",
        "hi": "मकान या फ्लैट नंबर और गली क्या है?",
        "ta": "வீடு அல்லது பிளாட் எண், தெரு பெயர் என்ன?",
    },
    "ask_landmark": {
        "en": "What is a well-known place near you, such as a shop, temple or school?",
        "hinglish": "Aapke paas koi jaani-maani jagah batayein, jaise dukaan, mandir ya school?",
        "hi": "आपके पास की कोई जानी-मानी जगह बताइए, जैसे दुकान, मंदिर या स्कूल?",
        "ta": "உங்கள் அருகில் உள்ள கடை, கோவில் அல்லது பள்ளி போன்ற ஒரு அடையாளம் சொல்லுங்கள்.",
    },
    "ask_pincode": {
        "en": "What is your 6-digit pincode?",
        "hinglish": "Aapka 6 digit ka pincode kya hai?",
        "hi": "आपका 6 अंकों का पिनकोड क्या है?",
        "ta": "உங்கள் 6 இலக்க பின்கோடு என்ன?",
    },
    "bad_pincode": {
        "en": "{pin} doesn't look like a full pincode. Please send all 6 digits.",
        "hinglish": "{pin} poora pincode nahi lag raha. Please poore 6 digit bhejiye.",
        "hi": "{pin} पूरा पिनकोड नहीं लग रहा। कृपया पूरे 6 अंक भेजिए।",
        "ta": "{pin} முழு பின்கோடு போல் இல்லை. 6 இலக்கங்களையும் அனுப்புங்கள்.",
    },
    "not_served": {
        "en": "Sorry, we don't deliver to {pin}. Is there another address with a different pincode?",
        "hinglish": "Sorry, hum {pin} par deliver nahi karte. Kya kisi aur pincode ka address hai?",
        "hi": "माफ़ कीजिए, हम {pin} पर डिलीवरी नहीं करते। क्या किसी और पिनकोड का पता है?",
        "ta": "மன்னிக்கவும், {pin} பகுதிக்கு டெலிவரி இல்லை. வேறு பின்கோடு உள்ள முகவரி உள்ளதா?",
    },
    # -- dates we cannot book ----------------------------------------------
    "sunday": {
        "en": "{day} is a Sunday and we don't deliver on Sundays.",
        "hinglish": "{day} ko Sunday hai, us din delivery nahi hoti.",
        "hi": "{day} को रविवार है, उस दिन डिलीवरी नहीं होती।",
        "ta": "{day} ஞாயிற்றுக்கிழமை, அன்று டெலிவரி இல்லை.",
    },
    "too_far": {
        "en": "We can only hold it for 3 days, up to {last}.",
        "hinglish": "Hum sirf 3 din, yaani {last} tak hi aa sakte hain.",
        "hi": "हम सिर्फ़ 3 दिन, यानी {last} तक ही आ सकते हैं।",
        "ta": "3 நாட்களுக்குள், அதாவது {last} வரை மட்டுமே வர முடியும்.",
    },
    "slot_over": {
        "en": "It is too late for that time today.",
        "hinglish": "Aaj us time ke liye ab der ho chuki hai.",
        "hi": "आज उस समय के लिए अब देर हो चुकी है।",
        "ta": "இன்று அந்த நேரத்திற்கு தாமதமாகிவிட்டது.",
    },
    "past": {
        "en": "That day has already passed.",
        "hinglish": "Wo din nikal chuka hai.",
        "hi": "वह दिन निकल चुका है।",
        "ta": "அந்த நாள் கடந்துவிட்டது.",
    },
    "earliest": {
        "en": "The earliest we can come is {day}, {slot}.",
        "hinglish": "Hum sabse jaldi {day} ko {slot} mein aa sakte hain.",
        "hi": "हम सबसे जल्दी {day} को {slot} में आ सकते हैं।",
        "ta": "நாங்கள் சீக்கிரமாக வரக்கூடியது {day}, {slot}.",
    },
    "offer": {
        "en": "Can we come on {day}, {slot} instead?",
        "hinglish": "Kya hum {day} ko {slot} mein aa sakte hain?",
        "hi": "क्या हम {day} को {slot} में आ सकते हैं?",
        "ta": "அதற்குப் பதிலாக {day}, {slot} வரலாமா?",
    },
    "offer_day": {
        "en": "Can we come on {day} instead? Morning, afternoon or evening?",
        "hinglish": "Kya hum {day} ko aa sakte hain? Subah, dopahar ya shaam?",
        "hi": "क्या हम {day} को आ सकते हैं? सुबह, दोपहर या शाम?",
        "ta": "அதற்குப் பதிலாக {day} வரலாமா? காலை, மதியம் அல்லது மாலை?",
    },
    # -- reading the plan back ---------------------------------------------
    "check": {
        "en": "Please check: {plan}. Is this correct?",
        "hinglish": "Please check karein: {plan}. Kya ye sahi hai?",
        "hi": "कृपया देख लीजिए: {plan}। क्या यह सही है?",
        "ta": "சரிபாருங்கள்: {plan}. இது சரியா?",
    },
    "p_address": {
        "en": "new address {line1}, near {landmark}, {city} {pin}",
        "hinglish": "naya address {line1}, {landmark} ke paas, {city} {pin}",
        "hi": "नया पता {line1}, {landmark} के पास, {city} {pin}",
        "ta": "புதிய முகவரி {line1}, {landmark} அருகில், {city} {pin}",
    },
    "p_address_plain": {
        "en": "new address {line1}, {city} {pin}",
        "hinglish": "naya address {line1}, {city} {pin}",
        "hi": "नया पता {line1}, {city} {pin}",
        "ta": "புதிய முகவரி {line1}, {city} {pin}",
    },
    "p_prepaid": {
        "en": "pay ₹{amount} online instead of cash",
        "hinglish": "cash ki jagah ₹{amount} online payment",
        "hi": "नकद की जगह ₹{amount} ऑनलाइन भुगतान",
        "ta": "பணத்திற்குப் பதிலாக ₹{amount} ஆன்லைன் கட்டணம்",
    },
    "p_reattempt": {
        "en": "delivery on {day}, {slot}",
        "hinglish": "delivery {day} ko {slot} mein",
        "hi": "डिलीवरी {day} को {slot} में",
        "ta": "டெலிவரி {day}, {slot}",
    },
    "p_rto": {
        "en": "you don't want this order and we return it to {brand}",
        "hinglish": "aapko ye order nahi chahiye aur hum ise {brand} ko wapas bhej dein",
        "hi": "आपको यह ऑर्डर नहीं चाहिए और हम इसे {brand} को वापस भेज दें",
        "ta": "இந்த ஆர்டர் வேண்டாம், {brand}-க்கு திருப்பி அனுப்புகிறோம்",
    },
    "maybe_family": {
        "en": "Understood. Sometimes someone at home places the order.",
        "hinglish": "Samajh gaye. Kabhi kabhi ghar mein kisi aur ne order kiya hota hai.",
        "hi": "समझ गए। कभी-कभी घर में किसी और ने ऑर्डर किया होता है।",
        "ta": "புரிந்தது. சில நேரம் வீட்டில் வேறு யாராவது ஆர்டர் செய்திருக்கலாம்.",
    },
    "what_change": {
        "en": "No problem. What should I change?",
        "hinglish": "Koi baat nahi. Kya badalna hai?",
        "hi": "कोई बात नहीं। क्या बदलना है?",
        "ta": "பரவாயில்லை. எதை மாற்ற வேண்டும்?",
    },
    # -- after the TMS has accepted it -------------------------------------
    "done_reattempt": {
        "en": "Done. Delivery is booked for {day}, {slot}.",
        "hinglish": "Ho gaya. Delivery {day} ko {slot} ke liye book hai.",
        "hi": "हो गया। डिलीवरी {day} को {slot} के लिए बुक है।",
        "ta": "முடிந்தது. டெலிவரி {day}, {slot} பதிவு செய்யப்பட்டது.",
    },
    "keep_cash": {
        "en": "Please keep ₹{amount} in cash ready.",
        "hinglish": "Please ₹{amount} cash ready rakhein.",
        "hi": "कृपया ₹{amount} नकद तैयार रखें।",
        "ta": "₹{amount} பணம் தயாராக வைத்திருங்கள்.",
    },
    "done_address": {
        "en": "Your address is updated.",
        "hinglish": "Aapka address update ho gaya hai.",
        "hi": "आपका पता अपडेट हो गया है।",
        "ta": "உங்கள் முகவரி புதுப்பிக்கப்பட்டது.",
    },
    "done_prepaid": {
        "en": "You can now pay ₹{amount} online here: {link}",
        "hinglish": "Ab aap ₹{amount} yahan online pay kar sakte hain: {link}",
        "hi": "अब आप ₹{amount} यहाँ ऑनलाइन दे सकते हैं: {link}",
        "ta": "இப்போது ₹{amount} இங்கே ஆன்லைனில் செலுத்தலாம்: {link}",
    },
    "done_rto": {
        "en": "Done. We will return this order to {brand}. You don't need to do anything.",
        "hinglish": "Ho gaya. Hum ye order {brand} ko wapas bhej denge. Aapko kuch karne ki zaroorat nahi.",
        "hi": "हो गया। हम यह ऑर्डर {brand} को वापस भेज देंगे। आपको कुछ करने की ज़रूरत नहीं।",
        "ta": "முடிந்தது. இந்த ஆர்டரை {brand}-க்கு திருப்பி அனுப்புகிறோம். நீங்கள் எதுவும் செய்ய வேண்டாம்.",
    },
    "done_stop": {
        "en": "You won't get any more messages from us about this order.",
        "hinglish": "Is order ke baare mein ab aapko koi message nahi aayega.",
        "hi": "इस ऑर्डर के बारे में अब आपको कोई संदेश नहीं आएगा।",
        "ta": "இந்த ஆர்டர் பற்றி இனி எந்த செய்தியும் வராது.",
    },
    "queued": {
        "en": "I have noted this, but our system is slow right now. It is not confirmed yet. I will message you here once it is.",
        "hinglish": "Maine note kar liya hai, par abhi hamara system slow hai. Ye abhi confirm nahi hua. Confirm hote hi yahin message karunga.",
        "hi": "मैंने नोट कर लिया है, पर अभी हमारा सिस्टम धीमा है। यह अभी पक्का नहीं हुआ। पक्का होते ही यहीं संदेश भेजूँगा।",
        "ta": "குறித்துக்கொண்டேன், ஆனால் எங்கள் சிஸ்டம் இப்போது மெதுவாக உள்ளது. இன்னும் உறுதியாகவில்லை. உறுதியானதும் இங்கே சொல்கிறேன்.",
    },
    "already_booked": {
        "en": "Your delivery is already booked for {day}, {slot}.",
        "hinglish": "Aapki delivery pehle se {day} ko {slot} ke liye book hai.",
        "hi": "आपकी डिलीवरी पहले से {day} को {slot} के लिए बुक है।",
        "ta": "உங்கள் டெலிவரி ஏற்கனவே {day}, {slot} பதிவாகியுள்ளது.",
    },
    "change_by_team": {
        "en": "A booked visit can only be changed by our team, so I have passed your request to them. They will reply here.",
        "hinglish": "Book ho chuki delivery sirf hamari team badal sakti hai, isliye maine aapki request unhe bhej di hai. Wo yahin reply karenge.",
        "hi": "बुक हो चुकी डिलीवरी सिर्फ़ हमारी टीम बदल सकती है, इसलिए मैंने आपकी बात उन्हें भेज दी है। वे यहीं जवाब देंगे।",
        "ta": "பதிவான டெலிவரியை எங்கள் குழு மட்டுமே மாற்ற முடியும், எனவே உங்கள் கோரிக்கையை அவர்களுக்கு அனுப்பியுள்ளேன். அவர்கள் இங்கே பதிலளிப்பார்கள்.",
    },
    # -- everything else ---------------------------------------------------
    "no_promise": {
        "en": "I can't offer discounts or refunds. I can arrange another delivery or a return.",
        "hinglish": "Main discount ya refund nahi de sakta. Dobara delivery ya return karwa sakta hoon.",
        "hi": "मैं छूट या रिफंड नहीं दे सकता। दोबारा डिलीवरी या वापसी करवा सकता हूँ।",
        "ta": "தள்ளுபடி அல்லது பணம் திரும்பத் தர என்னால் முடியாது. மீண்டும் டெலிவரி அல்லது திருப்பி அனுப்ப ஏற்பாடு செய்யலாம்.",
    },
    "which_one": {
        "en": "Which would you like?",
        "hinglish": "Aap kya chahenge?",
        "hi": "आप क्या चाहेंगे?",
        "ta": "எது வேண்டும்?",
    },
    "close_polite": {
        "en": "Sorry for the trouble. I won't bother you further. If you need help with this order, our support team is on this chat.",
        "hinglish": "Pareshani ke liye maaf kijiye. Main aur message nahi karunga. Is order mein madad chahiye to hamari team isi chat par hai.",
        "hi": "परेशानी के लिए माफ़ कीजिए। मैं और संदेश नहीं भेजूँगा। इस ऑर्डर में मदद चाहिए तो हमारी टीम इसी चैट पर है।",
        "ta": "சிரமத்திற்கு மன்னிக்கவும். இனி தொந்தரவு செய்ய மாட்டேன். இந்த ஆர்டரில் உதவி வேண்டும் என்றால் எங்கள் குழு இந்த சாட்டில் உள்ளது.",
    },
    "redirect": {
        "en": "I can only help with your delivery.",
        "hinglish": "Main sirf aapki delivery mein madad kar sakta hoon.",
        "hi": "मैं सिर्फ़ आपकी डिलीवरी में मदद कर सकता हूँ।",
        "ta": "உங்கள் டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்.",
    },
    "when_free": {
        "en": "No problem. When you are free, just send the day and morning, afternoon or evening. We can come up to {last}, except Sunday.",
        "hinglish": "Koi baat nahi. Jab free hon, bas din aur subah, dopahar ya shaam bata dijiye. Hum {last} tak aa sakte hain, Sunday chhod kar.",
        "hi": "कोई बात नहीं। जब फ़्री हों, बस दिन और सुबह, दोपहर या शाम बता दीजिए। हम {last} तक आ सकते हैं, रविवार छोड़कर।",
        "ta": "பரவாயில்லை. நேரம் கிடைக்கும்போது நாள், காலை, மதியம் அல்லது மாலை என்று அனுப்புங்கள். {last} வரை வர முடியும், ஞாயிறு தவிர.",
    },
    "return_or_visit": {
        "en": "Should we send the order back, or do you want another delivery?",
        "hinglish": "Order wapas bhej dein, ya aap dobara delivery chahte hain?",
        "hi": "ऑर्डर वापस भेज दें, या आप दोबारा डिलीवरी चाहते हैं?",
        "ta": "ஆர்டரை திருப்பி அனுப்பவா, அல்லது மீண்டும் டெலிவரி வேண்டுமா?",
    },
    "sorry_damaged": {
        "en": "Sorry about that. I have told our team the parcel was damaged.",
        "hinglish": "Iske liye maaf kijiye. Maine team ko bata diya hai ki parcel kharab tha.",
        "hi": "इसके लिए माफ़ कीजिए। मैंने टीम को बता दिया है कि पार्सल ख़राब था।",
        "ta": "மன்னிக்கவும். பார்சல் சேதமடைந்திருந்ததை எங்கள் குழுவிடம் தெரிவித்துவிட்டேன்.",
    },
    "unclear": {
        "en": "Sorry, I didn't understand that.",
        "hinglish": "Sorry, main samajh nahi paya.",
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाया।",
        "ta": "மன்னிக்கவும், எனக்குப் புரியவில்லை.",
    },
    "to_team": {
        "en": "I have passed this to our team. Someone will reply here.",
        "hinglish": "Maine ye hamari team ko bhej diya hai. Koi yahin reply karega.",
        "hi": "मैंने यह हमारी टीम को भेज दिया है। कोई यहीं जवाब देगा।",
        "ta": "இதை எங்கள் குழுவிற்கு அனுப்பியுள்ளேன். ஒருவர் இங்கே பதிலளிப்பார்.",
    },
    "sorry_missed": {
        "en": "Sorry about that. I have reported it to our team.",
        "hinglish": "Iske liye maaf kijiye. Maine team ko bata diya hai.",
        "hi": "इसके लिए माफ़ कीजिए। मैंने टीम को बता दिया है।",
        "ta": "அதற்கு மன்னிக்கவும். எங்கள் குழுவிற்குத் தெரிவித்துள்ளேன்.",
    },
    "wrong_number": {
        "en": "Sorry, we have the wrong number. We won't message you again about this order.",
        "hinglish": "Sorry, hamare paas galat number hai. Is order ke liye ab message nahi aayega.",
        "hi": "माफ़ कीजिए, हमारे पास ग़लत नंबर है। इस ऑर्डर के लिए अब संदेश नहीं आएगा।",
        "ta": "மன்னிக்கவும், எங்களிடம் தவறான எண் உள்ளது. இந்த ஆர்டர் பற்றி இனி செய்தி வராது.",
    },
    "who_we_are": {
        "en": "This is Dellivery, the courier for your {brand} order: {item}, ₹{amount}, tracking number {awb}. We will never ask for an OTP, PIN or card details here.",
        "hinglish": "Ye Dellivery hai, aapke {brand} order ka courier: {item}, ₹{amount}, tracking number {awb}. Hum yahan kabhi OTP, PIN ya card details nahi maangenge.",
        "hi": "यह Dellivery है, आपके {brand} ऑर्डर का कूरियर: {item}, ₹{amount}, ट्रैकिंग नंबर {awb}। हम यहाँ कभी OTP, PIN या कार्ड की जानकारी नहीं माँगेंगे।",
        "ta": "இது Dellivery, உங்கள் {brand} ஆர்டரின் கூரியர்: {item}, ₹{amount}, கண்காணிப்பு எண் {awb}. OTP, PIN அல்லது கார்டு விவரங்களை இங்கே ஒருபோதும் கேட்க மாட்டோம்.",
    },
    "the_order": {
        "en": "It is {item} from {brand}, ₹{amount} on delivery.",
        "hinglish": "Ye {brand} ka {item} hai, delivery par ₹{amount} dene hain.",
        "hi": "यह {brand} का {item} है, डिलीवरी पर ₹{amount} देने हैं।",
        "ta": "இது {brand}-இன் {item}, டெலிவரியின் போது ₹{amount}.",
    },
    "noted": {
        "en": "I'll add that note for the courier.",
        "hinglish": "Main ye note courier ke liye likh dunga.",
        "hi": "मैं यह नोट कूरियर के लिए लिख दूँगा।",
        "ta": "இந்தக் குறிப்பை கூரியருக்குச் சேர்க்கிறேன்.",
    },
    "you_are_welcome": {
        "en": "Thank you. You're all set.",
        "hinglish": "Dhanyavaad. Sab ho gaya hai.",
        "hi": "धन्यवाद। सब हो गया है।",
        "ta": "நன்றி. எல்லாம் முடிந்தது.",
    },
    "call_hello": {
        "en": "Hello {name}, this is an automated call from Dellivery about your {brand} order.",
        "hinglish": "Namaste {name}, ye Dellivery ki taraf se aapke {brand} order ke baare mein automatic call hai.",
        "hi": "नमस्ते {name}, यह Dellivery की ओर से आपके {brand} ऑर्डर के बारे में स्वचालित कॉल है।",
        "ta": "வணக்கம் {name}, இது உங்கள் {brand} ஆர்டர் பற்றி Dellivery-இன் தானியங்கி அழைப்பு.",
    },
    "call_address": {                                      # an address is typed, not spoken: speech goes to a third party
        "en": "For the address, please type it in the chat we just sent you, so there is no mistake. Thank you.",
        "hinglish": "Address ke liye, please humare chat message ka jawab likh kar dein, taaki galti na ho. Dhanyavaad.",
        "hi": "पते के लिए, कृपया हमारे चैट संदेश का जवाब लिखकर दें, ताकि गलती न हो। धन्यवाद।",
        "ta": "முகவரியை, தவறு வராமல் இருக்க, நாங்கள் அனுப்பிய அரட்டையில் எழுதுங்கள். நன்றி.",
    },
    "call_confirm": {                                      # speech recognition often misses a lone "yes", so ask for more words
        "en": "Please say: yes, correct. Or say: no, change it.",
        "hinglish": "Boliye: haan, sahi hai. Ya boliye: nahi, badalna hai.",
        "hi": "बोलिए: हाँ, सही है। या बोलिए: नहीं, बदलना है।",
        "ta": "ஆமா, சரி என்று சொல்லுங்கள். அல்லது இல்லை, மாற்றணும் என்று சொல்லுங்கள்.",
    },
    "call_link": {
        "en": "We have sent the payment link to your chat.",
        "hinglish": "Payment link humne aapke chat par bhej diya hai.",
        "hi": "भुगतान का लिंक हमने आपकी चैट पर भेज दिया है।",
        "ta": "பணம் செலுத்தும் இணைப்பை உங்கள் அரட்டைக்கு அனுப்பியுள்ளோம்.",
    },
    "reminder": {
        "en": "A quick reminder about your {brand} order. If we don't hear from you, our team will take a look.",
        "hinglish": "Aapke {brand} order ke baare mein ek reminder. Jawab nahi mila to hamari team dekhegi.",
        "hi": "आपके {brand} ऑर्डर के बारे में एक रिमाइंडर। जवाब नहीं मिला तो हमारी टीम देखेगी।",
        "ta": "உங்கள் {brand} ஆர்டர் பற்றிய நினைவூட்டல். பதில் இல்லை என்றால் எங்கள் குழு பார்க்கும்.",
    },
}


def say(key, lang, **facts):
    return T[key][lang].format(**facts)
