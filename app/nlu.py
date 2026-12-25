"""Understanding a customer message with rules: English, Hinglish, Hindi and Tamil.

Rules read most messages. They are free, instant and never send an address to an
AI company. Only messages the rules cannot read go to the AI model (see llm.py).
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

DIGITS = {ord(c): str(i) for block in ("०१२३४५६७८९", "௦௧௨௩௪௫௬௭௮௯") for i, c in enumerate(block)}
DEVANAGARI, TAMIL = re.compile(r"[\u0900-\u097F]"), re.compile(r"[\u0B80-\u0BFF]")


@dataclass
class Understanding:
    text: str = ""
    lang: str | None = None          # None: too short to tell, keep the current language
    yes: bool = False
    no: bool = False
    stop: bool = False
    abuse: bool = False
    promise: bool = False            # asks for a discount, refund or freebie
    rto: bool = False                # does not want it / never ordered it
    never_ordered: bool = False
    prepaid: bool = False
    cash: bool = False               # wants to stay on cash
    damaged: bool = False            # the parcel was open, torn or broken at the door
    flexible: bool = False           # any time is fine
    earliest: bool = False           # "when is the earliest you can come?"
    busy: bool = False               # cannot talk right now
    elsewhere: bool = False          # wants it at another address, not given yet
    no_cash: bool = False            # has no money now, or asks us to wait without naming a day
    wants_it: bool = False
    day: date | None = None
    slot: str | None = None
    pincode: str | None = None
    bad_pincode: str | None = None   # looks like a pincode but is not 6 digits
    line1: str | None = None
    landmark: str | None = None
    house_no: str | None = None      # only the house number was wrong
    address_fine: bool = False       # "the address is correct, he did not search properly"
    address_talk: bool = False       # the message is about an address: never goes to the AI
    human: bool = False
    wrong_number: bool = False
    already_got: bool = False
    fake_attempt: bool = False       # "nobody came": the courier may have marked it falsely
    trouble: str | None = None       # not_received | paid | courier: a problem no booking can solve, see TROUBLE
    doubt: bool = False              # asks who we are or whether this is a scam
    ask_item: bool = False
    ask_amount: bool = False
    ask_when: bool = False
    offtopic: bool = False
    note: str | None = None
    source: str = "rules"
    extra: dict = field(default_factory=dict)

    def has_action(self):
        return bool(self.day or self.slot or self.pincode or self.bad_pincode or self.line1
                    or self.prepaid or self.rto or self.landmark)

    def understood(self):
        return bool(self.has_action() or self.yes or self.no or self.stop or self.abuse or self.promise
                    or self.human or self.wrong_number or self.already_got or self.fake_attempt
                    or self.doubt or self.trouble or self.address_fine or self.house_no or self.ask_item or self.ask_amount or self.ask_when or self.offtopic
                    or self.wants_it or self.cash or self.no_cash or self.note or self.damaged or self.flexible or self.earliest or self.busy or self.elsewhere)


def clean(text: str) -> str:
    t = unicodedata.normalize("NFC", text).translate(DIGITS).lower()
    t = t.replace("’", "'").replace("\u200d", "").replace("\u200c", "").replace("़", "")
    for joined, plain in (("ज़", "ज"), ("ड़", "ड"), ("ढ़", "ढ"), ("फ़", "फ"), ("क़", "क")):
        t = t.replace(joined, plain)
    return re.sub(r"\s+", " ", t).strip()


def rx(*words):
    """Match any of these. Latin words match whole words; Indian scripts match anywhere."""
    parts = [rf"(?<![a-z]){w}(?![a-z])" if re.search("[a-z]", w) else w for w in words]
    return re.compile("|".join(parts))


# --- language -------------------------------------------------------------
HINGLISH_STRONG = rx("hai", "hain", "nahi+n?", "nhi", "kal", "parson?", "haan+", "han", "ji", "mujhe", "mera", "meri", "ghar",
                     "kya", "karo", "karna", "kar", "bhej\\w*", "chah?iye", "theek", "thik", "sahi", "aaj", "subah", "dopah?ar",
                     "sha+m", "raat", "paise?", "bhaiya", "bhai", "wapa?s", "abhi", "baad", "koi", "tha", "thi", "hoo?n",
                     "maine", "kiya", "galat", "ke paas", "accha?", "aap", "tum", "mat", "lunga", "loonga", "lungi", "dunga",
                     "kaun", "kitna", "kitne", "kyun?", "batao", "bekaar", "pagal", "raha", "rahi", "aana", "aaya", "dena", "lena",
                     "somwar", "mangalwar", "budhwar", "guruwar", "shukrawar", "shaniwar", "itwar", "ravivar", "tarikh", "baje",
                     "jana", "jao", "pe", "hu", "hoon", "warna", "band", "ruko", "chhod", "aur", "lekin", "pata", "makaan", "gali", "nakad", "kripya", "wala")
TANGLISH = rx("naalai\\w*", "nalaik\\w*", "venum", "vendam", "vendaam", "illai?", "aama+", "sari", "saringa", "kaalai\\w*",
              "mathiyam", "maalai\\w*", "innaik\\w*", "anuppunga", "vaanga", "enna", "evlo", "panam", "podhum")
ENGLISH = rx("pl[sz]", "dlvr\\w*", "2morrow", "2moro", "tmrw?", "b4", "the", "is", "it", "please", "tomorrow", "today", "deliver\\w*", "address", "want", "not", "my", "i", "you", "yes",
             "correct", "order\\w*", "sorry", "send", "what", "can", "will", "after", "home", "near", "come", "house", "no")
KANNADA = rx("naale", "nale", "naalege", "hodu", "kalsi", "naadiddu", "nadiddu", "sanje", "beligge", "belagge", "madhyahna", "houdu", "howdu", "haudu", "beku", "beda", "kodi", "banni", "[\u0C80-\u0CFF]+")
NEUTRAL = rx("ok", "okay", "stop", "upi", "cod", "k")


def detect_lang(t: str) -> str | None:
    if TAMIL.search(t):
        return "ta"
    if DEVANAGARI.search(t):
        return "hi"
    if KANNADA.search(t):
        return "en"
    hing, tang, eng = (len(p.findall(t)) for p in (HINGLISH_STRONG, TANGLISH, ENGLISH))
    if tang and tang >= hing and tang >= eng:
        return "ta"
    if hing and hing * 2 >= eng:
        return "hinglish"
    if eng and not NEUTRAL.fullmatch(t):
        return "en"
    return None


# --- STOP, abuse, promises ------------------------------------------------
STOP_ONLY = re.compile(r"(please |pls |plz )?(stop|unsubscribe|opt ?out|रुको|बंद करो|बंद कीजिए|நிறுத்து\S*|ஸ்டாப்|स्टॉप)"
                       r"( it| this| now| please| pls| plz| karo| करो)?[\s.!]*")
STOP_MSG = re.compile(
    r"(stop|do ?n[o']?t|never|no more|quit)\s+(ever\s+)?(send(ing)?\s+(me\s+)?((any|more|these|this|such|all)\s+)*(messages?|msgs?|sms|texts?)"
    r"|(messag(e|ing)|text(ing)?|contact(ing)?|whatsapp(ing)?|msg|disturb(ing)?)(\s+(me|us|again)|\s*[.!]*$)|call(ing)?\s+(me|us)(?!\s+before))"
    r"|(stop|quit) (calling|messaging|texting|contacting|whatsapping)( (and|or|&) \w+ing)+ (me|us)|(idiots?|stupid|fools?|useless|bastards?|pagal|bewakoof)\W+(just |please )?stop\W*$|^((mujhe|please|pls|dobara|ab|ye|yeh|मुझे|दोबारा|अब) )*(phone|call|फोन|कॉल) (mat|मत) (kar\w*|करो|करना|कीजिए|करें)\W*$"
    r"|no more (messages?|msgs?|calls?)|(?<![a-z])band\s+(karo|kar do|kijiye|kardo)\s+(\w+\s+){0,3}(messages?|msgs?|sms)|dobara (message|msg|sms) mat"
    r"|unsubscribe|opt me out|remove (me|my (number|name|phone))|delete my (number|contact)|take me off|(do ?n[o']?t|never) (contact|disturb|bother|spam|text|msg|message|whatsapp)( to)? (me|us|this|here|again|any ?more)|leave me alone"
    r"|(?<![a-z])stop\s+(bhej\w*|karo|kar do|message)"
    r"|(bhejna|message|msg|messages|sms)\s+(karna\s+)?(band|bandh)\s*(karo|kar do|kijiye|kardo)?"
    r"|(message|msg|sms)\s+mat\s+(bhej\w*|kar\w*)|mat\s+bhejo\s+(message|msg)"
    r"|(मैसेज|संदेश|मेसेज)\s*((भेजना|करना)\s*)?(मत|बंद|नहीं चाहिए)|(भेजना|करना)\s*बंद|बंद\s*(करो|कीजिए|कर दो)\s*(\S+\s+)?(मैसेज|मेसेज|संदेश)"
    r"|(மெசேஜ்|செய்தி)\S*\s*(அனுப்ப\s*|பண்ண\s*)?(வேண்டாம்|வேணாம்|அனுப்பாதீ\S*|பண்ணாதீ\S*|பண்ணாத\S*|நிறுத்து\S*)|அனுப்பாதீ\S*")
ABUSE = rx("idiots?", "useless", "stupid", "fools?", "morons?", "bastards?", "shit\\w*", "bullshit", "fuck\\w*", "go to hell",
           "worst", "scam\\w*", "fraud\\w*", "chor", "bekaar", "bakwas", "pagal", "dimaag", "dimag", "kutt\\w*", "kamin\\w*",
           "harami\\w*", "saale?", "gadh\\w*", "bewakoof ho", "nikamm\\w*", "ghatiya", "crap", "wasting my time", "waste of time",
           "बेकार", "पागल", "दिमाग", "घटिया", "कुत्त", "कमीन", "हरामी", "साले", "गधे", "चोर", "निकम्म", "परेशान मत",
           "பயனற்ற", "தொல்லை", "முட்டாள்", "நாய", "திருட", "கேவல")
PROMISE = rx("discounts?", "refunds?", "cashback", "coupon\\w*", "\\d+ ?% ?(off)?", "free delivery", "compensation", "offer", "muft",
             "free mein", "kam kar\\w*", "price kam", "sasta", "paise? wapas", "less price", "reduce",
             "छूट", "रिफंड", "डिस्काउंट", "मुफ्त", "पैसे वापस", "कम कर", "ऑफर",
             "தள்ளுபடி", "ரீஃபண்ட்", "இலவச", "பணம் திரும்ப", "விலை குறை", "டிஸ்கவுண்ட்")

# --- outcomes -------------------------------------------------------------
NEVER = re.compile(
    r"(never|did ?n[o']?t|did not|have ?n[o']?t|not)\s+(\w+\s+)?(order\w*|book\w*|buy|bought|purchase\w*|placed? (this|that|any|the|an|it))"
    r"|order\s+(hi\s+)?(nahi+n?|nhi)\s+(ki\w*|kar\w*|diya)|(nahi+n?|nhi)\s+(mangaya|mangwaya)|mang(w)?aya\s+(hi\s+)?(nahi+n?|nhi)|(nobody|no ?one|none)( \w+){0,4} (ordered|bought|booked)|(kisi ne|kisine)( \w+){0,3} (nahi+n?|nhi)( \w+)? (order|mang)\w*"
    r"|not my order|mera order (nahi+n?|nhi)|order (mera|hamara) (nahi+n?|nhi)|order मेरा नहीं|ऑर्डर मेरा नहीं|ஆர்டர் பண்ணது இல்ல|என் ஆர்டர் இல்ல"
    r"|ऑर्डर\s*(ही\s*)?नहीं|नहीं\s*(किया|मंगाया|मंगवाया)|ऑर्डर नहीं"
    r"|ஆர்டர்\s*(\S+\s*)?(செய்யவில்லை|செய்யலை|பண்ணல\S*|பண்ண(வே)?\s*இல்ல\S*|போடல\S*)|order pannala")
NOT_DONE = re.compile(r"(nahi+n?|nhi)\s+kiy\w*|नहीं\s*किया")   # "nahi kiya": the order, unless they talk about a call or a visit
ABOUT_COURIER = re.compile(r"call|phone|contact|bell|message|msg|try|attempt|aaya|deliver|कॉल|फोन|फोन|संपर्क|डिलीवर")
OR_CANCEL = re.compile(r"(?<![a-z])(warna|varna|nahi+ to+h?|otherwise|or else|or)\s+(\w+\s+){0,3}(cancel|return|refuse)\w*(\s+(it|kar\w*|do|dunga|dungi|krdo))*|(नहीं तो|वरना)\s+(\S+\s+){0,3}(कैंसल|कैंसिल|रद्द|वापस)(\s+(कर\S*|दो|दूँगा))*"
                       r"|(இல்லன்னா|இல்லாட்டி|இல்லனா)\s+(\S+\s+){0,2}(கேன்சல்|ரத்து|வேண்டாம்)\S*")
BUSY = re.compile(r"(?<![a-z])(in|at) (a |my |the )?(class|meeting|lab|exam|lecture|movie|gym|hospital)(?![a-z])|driving|(?<![a-z])busy(?![a-z])|(call|text|message|reply) (you |u )?(later|back|in)|(\d|two|do) min(ute)?s?\s*(me|mein|baad|wait|ruk|later)"
                  r"|call kart[ai]|baad me(in)? (ba?ta|bol|call|baat)|class (me|mein) h|meeting (me|mein) h|बाद में (बता|बात|कॉल)|व्यस्त|அப்புறம் (சொல்|பேச)|பிஸி")
DAMAGED = re.compile(r"(?<![a-z])(damaged?|torn|broken|phat[aiei]|toot[aiei]|tut[aiei]|leak(ing|ed)?|khul[aiei] hu\w*|already open(ed)?|seal (open|broken|tut\w*))(?![a-z])|फटा|टूटा|खुला हुआ|உடைந்|கிழிந்")
FLEXIBLE = re.compile(r"when ?ever|any ?time|any ?day|you decide|up to you|as you (wish|like)|kabhi bhi|kisi bhi (din|time|samay)|koi bhi (din|time)|jab (marzi|mann|chaho)|कभी भी|किसी भी (दिन|समय)|எப்ப(ோது)? வேண?ாலும்|எப்போ வேணும்னாலும்|எந்த நேரமும்")
ELSEWHERE = re.compile(r"(deliver|send|bring|bhej\w*|laa?o)( it)? (to|at|on) (my )?(office|work|home|other|another|different|new|hostel|pg)|(moved|shifted|shift) (to )?(a |an |my )?(new|another|different|other) (house|home|place|flat|room|pg|hostel|city)|ghar (badal|shift)\w*|(change|update|new|different|another|dusr[aei]|naya|doosr[aei]) (the |my )?(delivery )?(address|location|pata)|address (change|badal)\w*|(office|dusr[ei] (jagah|address)) (pe|par|me|mein) (bhej|de|la)|पता बदल|दूसरे पते|வேற (முகவரி|அட்ரஸ்)|முகவரி மாற்ற")
RETURN = re.compile(
    r"(do ?n[o']?t|do not|no longer|not)\s+(\w+\s+)?(want|need|interested)\b(?!\s+(a |any )?(discount|to pay|to talk|refund))"
    r"|(?<![a-z])cancel\w*|return it|return the|take it back|send it back|return kar\w*|return this|(?<!not )(?<!i )(?<!will )(?<![a-z])return(?!\w| (home|on|by|back|from))"
    r"|(nahi+n?|nhi)\s+(chah?iye|chahta|chahti|lena|lunga|loonga|lungi)|(chah?iye|lena)\s+(hi\s+)?(nahi+n?|nhi)"
    r"|wapa?s\s+(le|bhej|kar)\w*|mat\s+(lao|laana|bhejo)(?!\s+(message|msg))|(want to|will|wanna|i'll) refuse"
    r"|नहीं\s*चाहिए|नही\s*चाहिए|नहीं\s*लेना|जरूरत\s*नहीं|नहीं\s*जरूरत|zaroorat nahi|रद्द|वापस\s*(ले|भेज|कर)|कैंसल|कैंसिल"
    r"|வேண்டாம்|ரத்து|திருப்பி\s*(அனுப்ப|எடுத்து)|vendam|vendaam")
NOT_CANCEL = re.compile(r"(never|did ?n[o']?t|did not) (say|said|tell|told)\b.*(want|refuse|cancel|return|no\b)|(nahi+n?|nhi|kab) (bola|kaha)|(नहीं|कब) (कहा|बोला)|வேண்டா\S*\s+(\S+\s+)?சொல்ல(வே|ல)?\s*(இல்ல\S*)?|"
                        r"still (want|need) (it|this|my|the)|(did ?n[o']?t|never|not) (\w+ )?(refuse|reject)\w*|(mana|refuse) (nahi+n?|nhi)|मना नहीं|மறுக்க(வே)? ?(இல்ல|வில்லை)|"
                        r"(do ?n[o']?t|do not|never|not to)\s+(cancel|return|(\w+ )?(send|take|bring) (it|this|my \w+|the \w+) back)|(cancel|return|wapa?s)\s+(mat|na|nahi+n?)"
                        r"|(रद्द|वापस|कैंसल|कैंसिल)\s*(मत|नहीं)|ரத்து\s*(செய்ய\s*)?(வேண்டாம்|செய்யாதீர்கள்)|திருப்பி\s*அனுப்ப\s*வேண்டாம்")
ONLINE = rx("online", "upi", "g ?pay", "google pay", "phone ?pe", "paytm", "prepaid", "payment link", "pay link", "link bhej\\w*",
            "link do", "send\\w* (me )?(a |the )?(\\w+ )?link", "pay now", "net ?banking", "credit card", "debit card", "by card", "qr",
            "ऑनलाइन", "यूपीआई", "लिंक", "गूगल पे", "फोनपे", "पेटीएम",
            "ஆன்லைன", "யுபிஐ", "லிங்க", "ஜிபே")
NO_ONLINE = re.compile(r"(no|not|do ?n[o']?t|can'?t|cannot|without)\s+(\w+\s+){0,3}(online|upi|gpay|paytm|link)(?! then)"
                       r"|(online|upi|gpay|link)\s+(\w+\s+)?(nahi+n?|nhi|mat)|(ऑनलाइन|यूपीआई)\s*(\S+\s*)?(नहीं|मत)"
                       r"|ஆன்லைன\S*\s*(\S+\s*)?(முடியாது|வேண்டாம்|இல்லை)")
CASH = re.compile(r"(only |by |in |pay |have |ready )?(?<![a-z])cash( only| ready| hi| de| dunga| ready hai)?(?![a-z])|नकद|कैश|பணமாக|ரொக்க|கேஷ்")
CASH_WANT = re.compile(r"cash (only|hi|ready|de|dunga|se|on delivery)|(will|only|by|have the|have|keep|arrange) (the )?cash|नकद (दूंगा|दूँगा|दूंगी|तैयार|ही|दे)|கேஷ்.*(தருகிறேன்|ரெடி|இருக்கு)|பணமாக(வே)?")
NO_MONEY = re.compile(r"(no|not|n't|dont|didnt|without)\s+(\w+\s+){0,2}(money|cash)|(paise?|paisa|cash)\s+(\w+\s+){0,2}(nahi+n?|nhi|khatam)"
                      r"|(पैसे|पैसा|नकद|कैश)\s*(\S+\s+)?नहीं|(பணம்|காசு|கேஷ்)\s*(\S+\s+)?(இல்ல|இல்லை)|(salary|sambalam|சம்பளம்|सैलरी|वेतन|तनख्वाह)")
CASH_LACK = re.compile(r"(no|not|n't|without)\s+(\w+\s+){0,3}cash|cash\s+(nahi+n?|nhi|khatam)|(नकद|कैश)\s*नहीं|பணம்\s*இல்லை|கேஷ்\s*இல்லை")
DOUBT = re.compile(r"(thought|felt|looked|seemed|sounds?|looks?|lag\w*|laga)( \w+){0,3} (fraud|scam|fake|spam)|(fraud|scam|fake|spam) (laga|lag rah\w*|samjha|samajh)|who (is|are) (this|you|u)|who('s| r) (this|u)|(is|are) (this|it|you|u) (a |an )?(\w+ )?(fraud|scam|fake|spam|real|genuine|legit)|(fraud|scam|fake|spam)( hai| toh nahi| to nahi| kya| call| message| msg)*\s*\?"
                   r"|(aap|tum|ye|yeh) kaun|kaun (ho|hai|bol)|kaise (maan|bharosa|trust|yakin)|how (do|can) i (know|trust|believe)"
                   r"|(आप|तुम|यह|ये) कौन|कौन (हो|हैं|है|बोल)|(धोखा|फ्रॉड|फर्जी|स्कैम)[^!]*\?|நீங்க(ள்)? யார்|யார் (நீ|இது)|(மோசடி|ஃபிராடு)[^!]*(\?|யா|வா)")
FAMILY_ORDER = re.compile(r"(brother|sister|son|daughter|wife|husband|mother|father|mom|mum|dad|papa|mummy|cousin|roommate|bhai|behen|didi|biwi|beta|beti|pati|patni)\w*( ne)?( \w+){0,2} (ordered|order (kiya|kari|ki)|mangaya|mangwaya|bought)"
                          r"|(भाई|बहन|बेटे|बेटी|पत्नी|पति|मम्मी|पापा) ने( \S+){0,2} (ऑर्डर|मंगाया|मंगवाया)|(தம்பி|அண்ணன்|அக்கா|தங்கை|மகன்|மகள்|மனைவி|கணவர்)( \S+){0,2} ஆர்டர்")
WANTS = re.compile(r"i want it|i (do |still )?want|i need it|yes i want|still need|haan? chah?iye|(?<!nahi )(?<!nahin )(?<!nhi )chah?iye"
                   r"|हाँ चाहिए|हां चाहिए|(?<!नहीं )चाहिए|(?<!இனி )வேண்டும்|வேணும்|venum|deliver again|try again|re-?deliver|bhej d[oi]|भेज दी|bring it|send it")

YES = re.compile(r"^(yes+|yeah+|yep+|yup+|ya+|yea|ok+|okay+|k+|sure|correct|right|confirm\w*|done|perfect|fine|good|great|agreed|proceed|y|👍|👌|✅"
                 r"|ha+n+|ha+|haa+n?|hn|hnn|hnji|ji|hanji|haanji|sahi|theek|thee?k|thik|bilkul|pakka|zaroor|kar do|kardo"
                 r"|हाँ|हां|हा|जी|सही|ठीक|बिल्कुल|पक्का|कर दो"
                 r"|ஆம்|ஆமா\S*|சரி\S*|ஓகே|aama+|sari|saringa|hou?du|howdu|haudu|ಹೌದು|ಸರಿ)(?![a-z\u0900-\u097F])|(that'?s|it is|this is|all) (correct|right|fine|good)|sahi hai|theek hai|thik hai"
                 r"|सही है|ठीक है|சரியா|சரி$")
NO = re.compile(r"^(no|nope|nah|not correct|wrong|incorrect|nahi+n?|nhi|na|galat|mat|नहीं|नही|गलत|ना|இல்லை|illa\w*|தவறு|வேண்டாம்)(?![a-z])"
                r"|not (right|correct)|galat hai|गलत है|sahi nahi|सही नहीं|not that|சரியில்லை")

THANKS = re.compile(r"thank|thanx|thnx|\bthn?ks?\b|\bty\b|\btq\b|dhanya?wa?a?d|shukriya|nandri|dhanyavada|see you|\bbye\b|धन्यवाद|शुक्रिया|நன்றி|ಧನ್ಯವಾದ")
AWAY = re.compile(r"((i will|i'll|i ll|we will|we'll) be|i am|i'm) (out|away|travel\w*)(?! for delivery)|(nobody|no ?one) (will be |is |'s )?(at |in )?(home|there|available)|(veetla|veettula|veetula)( \w+)? (illa\w*|irukka maat\w*)|(will not|won ?'?t|will n[o']?t|wont|not going to|can ?'?t|cannot|may not|not) be (at |in |my )*(home|there|available|around|in town|free)|(not|out of) (at home|home|town|station)"
                  r"|(ghar|room|office)( (pe|par|me|mein))? (nahi+n?|nhi)|nahi+n? (rahunga|rahungi|rahenge|hounga|milunga|milungi)|(घर|यहाँ)( पर| पे)? नहीं|नहीं (रहूँ|रहूं|मिलूँ|मिलूं)गा?|வீட்டில் இருக்க மாட்ட|வீட்டில் இல்ல")


LEAVE_IT = re.compile(r"never ?mind|(leave|forget) (it|that)|let it be|no need|not needed|rehne do|rahne do|chh?od(o| do)|zaroorat nahi|रहने दो|छोड़ो|ज़रूरत नहीं|வேண்டாம் விடு|பரவாயில்லை")


EARLIEST = re.compile(r"earliest|soonest|as soon as|(?<![a-z])asap(?![a-z])|when (is it|is that|can (you|u|it|i)|it is|its) (be )?(possible|come|deliver|get|earliest)|how (soon|fast)|jald[ia] (se jaldi|bhej|la|de|aa|kar)|jitni jaldi|kab (tak )?(aa|bhej|la|de) sak"
                      r"|जल्द से जल्द|जल्दी (भेज|ला|दे|आ)|कब (तक )?(आ|भेज|ला|दे) सक|சீக்கிரம்|எப்போ(து)? வர முடியும்")
GREETING = re.compile(r"\W*(hi+|hey+|hello+|helo|hlo|hloo+|hii+|namaste|namaskar\w*|vanakkam|good (morning|afternoon|evening)|नमस्ते|नमस्कार|हेलो|हैलो|வணக்கம்|ஹலோ|ನಮಸ್ಕಾರ)( (sir|madam|bhai|bro|ji|there))?\W*")
COMPLAINT = re.compile(r"(worst|pathetic|useless|horrible|terrible|bekaar|bakwas|ghatiya|बेकार|घटिया)\s+(\S+\s+)?(service|servic|delivery|experience|company|सर्विस|सेवा)")
INSULT = re.compile(r"idiot|stupid|fool|moron|bastard|shit|fuck|hell|pagal|kutt|kamin|harami|saal|gadh|पागल|कुत्त|कमीन|हरामी|साल|गधे")


def is_greeting(text):
    return bool(GREETING.fullmatch(clean(text)))


def is_complaint(text):
    """Unhappy with the service, but not insulting anyone."""
    t = clean(text)
    return bool(COMPLAINT.search(t)) and not INSULT.search(t)


def is_thanks(text):
    """A short thank-you, or only an emoji or a dot: nothing to act on."""
    t = clean(text)
    return not re.search(r"\w", t) or (len(t.split()) <= 6 and bool(THANKS.search(t)))


# --- day and slot ---------------------------------------------------------
WEEKDAYS = [rx("mon(day)?", "somwar", "सोमवार", "திங்கள்\\S*", "திங்கட்\\S*"), rx("tue(s|sday)?", "mangalwar", "मंगलवार", "செவ்வாய்\\S*"),
            rx("wed(nesday)?", "budhwar", "बुधवार", "புதன்\\S*"), rx("thu(rs?|rsday)?", "guruwar", "गुरुवार", "बृहस्पतिवार", "வியாழ\\S*"),
            rx("fri(day)?", "shukrawar", "शुक्रवार", "வெள்ளி\\S*"), rx("sat(urday)?", "shaniwar", "शनिवार", "சனி\\S*"),
            rx("sun(day)?", "itwar", "ravivar", "रविवार", "इतवार", "ஞாயிறு?\\S*")]
DAY_AFTER = rx("day aft\\w*( tomm?or+ow| tmrw?| tom)?", "parson?", "parsu", "after tomorrow", "naadiddu", "nadiddu", "ನಾಡಿದ್ದು", "(in|after) (2|two) days", "(2|two) days (later|from now)", "2 din( baad| mein| me)?", "do din( baad| mein| me)?",
               "परसों", "परसो", "दो दिन", "2 दिन", "நாளை மறுநாள்", "நாளன்னைக்கு", "நாளை மறு", "naalai marunaal", "2 நாள்", "இரண்டு நாள்")
THREE = rx("(in|after) (3|three) days", "3 din( baad| mein| me)?", "teen din( baad| mein| me)?", "तीन दिन", "3 दिन", "3 நாள்", "மூன்று நாள்", "tarso", "tarson", "नरसों")
TOMORROW = rx("tomm?or+ow", "tomoro", "2moro", "2morrow", "tmrw?", "tmr", "tom", "kal", "next day", "naale", "naalege", "nale(?! (ke|ki|ka|pe|par|wal[aie]))", "ನಾಳೆ", "कल", "நாளை\\S*", "நாளைக்கு", "naalaik\\w*", "nalaik\\w*", "naalai")
TODAY = rx("today", "tonight", "aaj", "abhi bhej\\w*", "right now", "आज", "இன்று", "இன்னைக்கு", "innaik\\w*")
FAR = rx("next week", "agle hafte", "agle week", "after (a |1 |one )?week", "next month", "(4|5|6|7|8|9|10|four|five|six|seven|ten) (days|din|दिन|நாள்)",
         "ek hafte", "अगले हफ्ते", "अगले सप्ताह", "अगले महीने", "அடுத்த வாரம்", "அடுத்த மாதம்", "agle mahine")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
SLOT_WORDS = {
    "morning": rx("mornin?g?s?", "mrng", "mrning", "subah", "savere", "breakfast", "early", "first thing", "asap in the day", "before noon", "beligge", "belagge", "ಬೆಳಿಗ್ಗೆ", "ಬೆಳಗ್ಗೆ", "सुबह", "सवेरे", "காலை\\S*", "kaalai\\w*", "kalaila"),
    "afternoon": rx("after ?noo?n", "aftn", "aftrnoon", "noon", "dop[ae]?he?a?r", "dupa?he?a?r", "lunch", "madhyahna", "ಮಧ್ಯಾಹ್ನ", "दोपहर", "மதிய\\S*", "பிற்பகல்", "mathiyam"),
    "evening": rx("evenin?g?s?", "eve?n?g?", "sha+m", "night", "tonight", "raat", "after office", "sanje", "ಸಂಜೆ", "शाम", "रात", "மாலை\\S*", "சாயங்கால\\S*", "இரவு\\S*", "maalai\\w*", "sayangalam"),
}
TIME = re.compile(r"(?<!\d)(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m|p\.m|ish|baje|बजे|மணி|o'?clock)|(?:after|before|b4|around|about|say|by|at|se)\s+(\d{1,2})(?!\d|\s*(?:am|pm|a\.m\.?|p\.m\.?|days|din|st|nd|rd|th|dec|jan)\b)")


BEFORE_NOON = re.compile(r"(before|by|b4) (lunch|noon|12( ?pm| noon| o'?clock| baje)?)(?!\d)|(lunch|dopah?a?r|12 baje|12)\s+(se|ke) (pehle|pahle|phle)|(दोपहर|लंच|12 बजे) से पहले|(மதியத்து\S*|12 மணி\S*) முன்\S*")
CLOCK_IN = {"morning": range(5, 12), "afternoon": range(12, 17), "evening": range(16, 24), }


CORRECTION = re.compile(r"(?:no[, ]+sorry|sorry[, ]+no|no[, ]+wait|wait[, ]+no|i mean|actually|nahi nahi|nahi ruko|matlab|rather)[, .]*")
HOUSE_FIX = re.compile(r"(?:house|flat|door|plot|ghar|makaan) (?:no\.?|number|ka number).*?(?:it'?s|its|is|should be|hai)?\s*(?<!not )(\d{1,4}[a-z]?)(?! ?hai nahi)\b", re.I)


def find_slot(t):
    parts = CORRECTION.split(t)
    if len(parts) > 1 and (last := find_slot(parts[-1]))[0]:   # "morning, no sorry, afternoon": the last word counts
        return last
    t = BEFORE_NOON.sub(" morning ", t)
    hits = [s for s, p in SLOT_WORDS.items() if p.search(t)]
    if len(hits) == 1:
        m = TIME.search(t)
        if m and (h := int(m.group(1) or m.group(4))) <= 23 and not {h, h + 12} & set(CLOCK_IN[hits[0]]):
            return None, hits + ["clock"]                  # "my flight lands at noon, so after 5": the two disagree
        return hits[0], hits
    if not hits and (m := TIME.search(t)):
        hour, half = int(m.group(1) or m.group(4)), m.group(3) or ""
        if hour > 23:
            return None, []
        if half.startswith("p") and hour < 12:
            hour += 12
        elif not half.startswith("a") and 1 <= hour <= 7:   # "after 6" means 6 PM
            hour += 12
        return ("morning" if hour < 12 else "afternoon" if hour < 16 else "evening"), [1]
    return None, hits


def find_day(t, today):
    """Returns (day, too_far, how_many_different_days_were_mentioned)."""
    found = []
    m = re.search(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?(" + "|".join(MONTHS) + r")[a-z]*|(" + "|".join(MONTHS)
                  + r")[a-z]*\s+(\d{1,2})(?!\d)|(?<![\d/-])(\d{1,2})[/-](\d{1,2})(?![\d/-])|(?<!\d)(\d{1,2})(?:st|nd|rd|th|\s*(?:tarikh|तारीख|ஆம் தேதி|தேதி))", t)
    after = re.search(r"after (?:the )?(\d{1,2})(?:st|nd|rd|th)(?! (?:cross|main|floor))|(?<!\d)(1[3-9]|2\d|3[01])(?:st|nd|rd|th| tarikh)? (?:ke baad|के बाद)", t)
    if after and (d := int(after.group(1) or after.group(2))) <= 31:
        for ahead in range(0, 62):                         # "after the 25th" means the 26th at the earliest
            if (today + timedelta(days=ahead)).day == d:
                return today + timedelta(days=ahead + 1), ahead > 10, 1
    if m:
        d = int(m.group(1) or m.group(4) or m.group(5) or m.group(7))
        mon = MONTHS.index(m.group(2) or m.group(3)) + 1 if (m.group(2) or m.group(3)) else int(m.group(6)) if m.group(6) else None
        for ahead in range(0, 62):                         # the next date that matches
            c = today + timedelta(days=ahead)
            if c.day == d and (mon is None or c.month == mon):
                return c, ahead > 10, 1
    if THREE.search(t):
        found.append(today + timedelta(days=3))
    rest = DAY_AFTER.sub(" ", t)
    if rest != t:
        found.append(today + timedelta(days=2))
    if TOMORROW.search(rest):
        found.append(today + timedelta(days=1))
    if TODAY.search(rest):
        found.append(today)
    for i, p in enumerate(WEEKDAYS):
        if p.search(rest):
            found.append(today + timedelta(days=(i - today.weekday()) % 7 or 7))
    found = sorted(set(found))
    if not found and FAR.search(t):
        return today + timedelta(days=7), True, 1
    return (found[0] if len(found) == 1 else None), False, len(found)


NOT_THAT_DAY = re.compile(r"(நாளை|நாளைக்கு|இன்று|இன்னைக்கு) வேண்டாம்")   # "not tomorrow", not "I do not want it"
BUT = re.compile(r"(?<![a-z])(?:but|lekin|magar|लेकिन|मगर|ஆனால்|ஆனா)\s+(.+)")


def after_but(text):
    """"Yes but only after 7": the condition behind the yes, or nothing."""
    m = BUT.search(clean(text))
    return m.group(1).strip(" .!") if m and len(m.group(1)) > 3 else None


ONLY_NOT = re.compile(r"(sorry )?(not|no) (tomorrow|today)\W*|(kal|parson?|aaj|कल|परसों|आज)( ko| को)? (nahi+n?|nhi|mat|नहीं|मत)( \S+){0,2}\W*|(நாளை|இன்று)\S* (வேண்டாம்|வராதீ\S*)\W*")


def on_time(t):
    """"Please be on time", "between 5 and 6": worth telling the courier, no reason to ask again."""
    return bool(re.search(r"on time|in time|time (pe|par|se)|jaldi|early|quick|late mat|(don'?t|do not|not) be late|between \d|\d+ (to|se|-) \d+|(?<!\d)\d{1,2} ?(am|pm|baje)", t))


def refuses_day(t):
    """"Not tomorrow" / "kal mat aana" about a visit that is already booked."""
    return drop_refused_day(t) != t or bool(ONLY_NOT.fullmatch(t))


NOT_DAY = re.compile(r"\b(not|no|nahi+n?|nhi|instead|except|नहीं|இல்லை|வேண்டாம்)\b")


A_DAY = r"(day after tomorrow|tomorrow|today|(on |this )?(mon|tues|wednes|thurs|fri|satur)day|kal|parson?|aaj|कल|परसों|आज|நாளை|இன்று)"
AWAY_ON = re.compile(rf"(will not|won ?'?t|wont|not going to|can ?'?t|cannot|may not) be (at |in )?(my )?(home|there|available|around|in town|free) {A_DAY}"
                     rf"|{A_DAY} (i |main |hum |मैं |நான் )?((will not|won ?'?t|wont|can ?'?t|cannot) be (at |in )?(home|there|available|around|free)"
                     r"|(ghar|room|office)( (pe|par|me|mein))? (nahi+n?|nhi) (hu|hoon|hun|rahunga|rahungi|rahenge|hounga)|(nahi+n?|nhi) (rahunga|rahungi|rahenge|milunga|milungi)"
                     r"|(घर|यहाँ)( पर| पे)? नहीं (हूँ|हूं|रहूँगा|रहूंगा|रहूँगी|रहूंगी)|வீட்டில் இருக்க மாட்ட\S*|வீட்டில் இல்ல\S*)")


def drop_refused_day(t):
    """'kal nahi, parso' / 'not tomorrow, day after': remove the day that was refused."""
    names = r"(day after tomorrow|tomorrow|today|kal|parson?|aaj|कल|परसों|आज|நாளை மறுநாள்|நாளை|இன்று)"
    slots = r"(morning|afternoon|evening|subah|dopahar|shaam|sham|सुबह|दोपहर|शाम|காலை|மதியம்|மாலை)"
    t = AWAY_ON.sub(" ", t)                                 # "I won't be home tomorrow": the day they are away
    until = r"(till|until|upto|up to|through|before|tak|तक|வரை)"
    day = r"(mon|tues?|wednes|thurs?|fri|satur|sun)day|tomorrow|kal|parson?|today|aaj"
    t = re.sub(rf"{until}\s+(the\s+)?({day})|({day})\s+tak\b", " ", t)      # "away till Thursday" is not the day they want
    t = re.sub(rf"(do ?n[o']?t|do not)\s+(\w+\s+){{1,3}}({day})", " ", t)            # "don't send it tomorrow, send Thursday"
    for words in (names, slots):
        t2 = re.sub(rf"\bnot\s+(in the\s+)?{words}|{words}(\s+(ko|mein|me|को|में))?\s+(nahi+n?|nhi|mat|not|नहीं|இல்லை|வேண்டாம்)(?!\s*(tha|thi|था|थी))", " ", t)
        if t2 != t and len(t2.strip(" ,.")) > 2:
            t = t2
    return t


# --- address --------------------------------------------------------------
ADDRESS_WORDS = rx("address", "adress", "addres", "pin ?codes?", "pin", "landmark", "house no\\.?", "house number", "flat", "plot", "door no\\.?",
                   "street", "road", "nagar", "colony", "sector", "apartments?", "building", "tower", "society", "residency", "enclave", "floor", "cross", "lane", "gali", "makaan", "near",
                   "opposite", "opp", "behind", "ghar ka number", "ke paas", "ke saamne", "ke piche", "h\\.? ?no\\.?",
                   "पता", "पिन ?कोड", "पिनकोड", "मकान", "फ्लैट", "के पास", "के सामने", "गली", "रोड", "नगर",
                   "முகவரி", "பின்கோடு", "பின் ?கோடு", "அருகில்", "வீட்டு எண்", "தெரு", "நகர்", "எதிரில்", "பக்கத்தில்")
LEAD = re.compile(
    r"^\s*(sorry[,.]?\s*)?(address galat hai|(the |my |full |new |correct |right )*(address|adress)( is| was)?( wrong| incorrect| not correct| changed)?"
    r"|house (no|number)\.? (is |was )?missing|(ghar|makaan) ka number missing (tha|hai)|galat (address|pata)"
    r"|पता गलत (है|था)|(मकान|घर) (नंबर|का नंबर) (नहीं|छूट)\S*\s*(था|है|गया)?|முகவரி தவறு\S*|வீட்டு எண் (இல்லை|விடுபட்ட\S*))\s*[.,:;।-]*\s*", re.I)
LEAD2 = re.compile(r"^\s*(please |pls )?(add|write|note|put)( this| the)?( address)?(?= )|^\s*(it is|it's|its|use|please (use|update|change)( it)?( to)?|update( it)?( to)?|change( it)?( to)?|deliver( it)? (to|at)(?![a-z])|(the |my )?(full|new|correct|right) address( is|:)?"
                   r"|(sahi|naya|mera|pura|poora) (address|pata)( hai)?|address( is)?|pata|(सही|नया|पूरा|मेरा) पता( है)?|(சரியான|புதிய|முழு) முகவரி)\s*[:,-]*\s*", re.I)
HOUSE_IS = re.compile(r"^\s*(the |my |our )?(house|flat|door|plot|home) (number|no\.?) is\s*:?\s*", re.I)
ADDRESS_FINE = re.compile(r"(address|adress|pata)( \w+){0,2} (correct|right|fine|ok|okay|same|sahi|theek|thik)(?! (one|address|hai kya))|(same|purana|old) (address|pata)(?! nahi)|(correct|right|sahi) (address|pata) (hi|hai|only)|पता( \S+)? (सही|ठीक)|முகவரி( \S+)? (சரி|அதே)")
PIN_BIT = re.compile(r"[,.]?\s*(and\s+)?((the\s+)?(pin ?codes?|pin|zip)( is| hai|:)?|पिन ?कोड( है)?|பின் ?கோடு)?\s*[-:]?\s*(?<!\d)(\d{3}\s?\d{3}|\d{4,8})(?!\d)(\s*(hai|है))?", re.I)
MARK_BEFORE = re.compile(r"(?:^|[,.]|\s)\s*(?:landmark|land mark|लैंडमार्क|near ?by|near|opposite|opp\.?|behind|beside|next to|close to|adjacent to)\s*(?:is|hai|to|:|-)?\s*([^,.;।]+)", re.I)
MARK_AFTER = re.compile(r"(?:^|[,.;])\s*([^,.;।]+?)\s+(?:ke (?:paas|pass|saamne|samne|piche|peeche|bagal(?: mein)?)|के (?:पास|सामने|पीछे|बगल में)|அருகில்|அருகே|எதிரில்|பக்கத்தில்|பின்னால்)(?=[\s,.;।]|$)", re.I)


WITH_COURIER = re.compile(r"(\w+ )?(wale|wala|wali|boy|man|guy|courier|driver|agent|executive|log|logo|logon|bhaiya|वाले|बॉय|कूरियर) (ke|के) (paas|pass|पास)", re.I)
COURIER_HAD_NO = re.compile(r"(wale|wala|boy|man|guy|courier|driver|agent|he|वाले|बॉय|कूरियर)( (ke|के) (paas|pass|पास))? (\w+ )?((did ?n[o']?t|did not|had no|no) (have |accept |take )?(\w+ )?(upi|online|qr|gpay|paytm|card)|(upi|online|qr|gpay|paytm|यूपीआई|ऑनलाइन) (\w+ )?(nahi+n?|nhi|नहीं)( (tha|thi|hai|था|थी|है|liya|leta))?)", re.I)
OPEN_HOURS = re.compile(r"(is |are )?(open|opens|closes?|closed|band|khula)( only)?( from| till| until| upto| up to| by| at| after)? ?\d{1,2}([:.]\d\d)?( ?(am|pm))?( (to|till|-) \d{1,2}( ?(am|pm))?)?", re.I)
COME_THEN = re.compile(r"(^|[,;.]\s*|\s+and\s+|\s+so\s+)(please |pls |plz )?(come|send|deliver|bring)\b(?! (it )?(to|at))[^,.;]*", re.I)
ONLY_PLACE = re.compile(r"(it is |it's |its |this is |that is |ye |yeh )?(my |our |the |mera |meri |mere )?(office|home|work|hostel|shop|college|flat|pg)( ka| ki)?( address| pata)?( hai)?", re.I)


TIME_WORD = re.compile(r"tomm?or+ow|tmrw?|today|kal|parson?|aaj|((mon|tues|wednes|thurs|fri|satur|sun)day)|morning|afternoon|evening|subah|dopah?ar|sha+m|\d{1,2}(am|pm|baje)|am|pm|baje"
                       r"|कल|परसों|आज|सुबह|दोपहर|शाम|बजे|(सोम|मंगल|बुध|गुरु|शुक्र|शनि)वार|நாளை\S*|இன்று|காலை\S*|மதியம்|மாலை\S*|naalai\w*|kaalai\w*|maalai\w*")
SEND_WORD = re.compile(r"deliver|send|bring|come|bhej\w*|bhijwa\w*|dena|dijiye|भेज\S*|दीजिए|அனுப்ப\S*|வாங்க")
FILLER = re.compile(r"please|pls|plz|yes|haan|ok|and|it|this|parcel|order|now|on|by|in|the|for|after|before|day|time|do|de|ko|me|mein|tak|pe|par|to|at|को|में|पर|दो|देना|तक")
TO_A_PLACE = re.compile(r"\b(to|at)\s+(?!\d{1,2}\s*(am|pm|baje|o|in|on|and|or)\b)\S+\s+[a-z]{3}", re.I)


def only_the_place(t):
    """Take "deliver tomorrow evening to ..." and "... kal subah bhej do" off the ends of every part of an address.
    Words in the middle stay, because Kal Bhairav Road and Friday Market are places."""
    kept = []
    for part in re.split(r"([,.;।]\s*)", t):
        words = part.split()
        kind = []
        for k, w in enumerate(words):
            x = clean(w).strip("!?")
            after = clean(words[k + 1]) if k + 1 < len(words) else ""
            hour = re.fullmatch(r"\d{1,2}", x) and re.fullmatch(r"am|pm|baje|बजे", after)
            kind.append("T" if hour or TIME_WORD.fullmatch(x) else "S" if SEND_WORD.fullmatch(x) else "f" if FILLER.fullmatch(x) else "x")
        kinds = "".join(kind)
        lead = re.match(r"[TSf]*", kinds).end()
        if lead and set(kinds[:lead]) & {"T", "S"}:
            if lead == len(words):                         # nothing but time: drop the part and the comma before it
                if kept:
                    kept.pop()
                continue
            joined = clean(words[lead - 1]) in ("to", "at")
            if joined or re.search(r"\d", words[lead]):
                words, kinds = words[lead:], kinds[lead:]
        tail = re.search(r"[TSf]*$", kinds).start()
        if tail and set(kinds[tail:]) & {"T", "S"}:
            words = words[:tail]
        kept.append(" ".join(words) + (" " if part[-1:].isspace() else "") if words else part)
    return "".join(kept).strip(" ,;")


TO_LABEL = re.compile(r"^[^\d,:]{0,40}?(address|adress|pata|पता|முகவரி)([^\d,:]{0,24}:|\s*(is|hai|है)?\s*-)\s*", re.I)


STREET = rx("road", "street", "nagar", "colony", "villa", "apartments?", "lane", "gali", "building", "society", "towers?", "रोड", "नगर", "गली", "தெரு", "நகர்")


def find_pincode(raw):
    t = raw.translate(DIGITS)
    t = PHONE.sub(" ", t)                                  # phone numbers are not pincodes
    good = re.findall(r"(?<!\d)([1-9]\d{2}\s?\d{3})(?!\d)", t)
    if good:
        return good[-1].replace(" ", ""), None
    m = re.search(r"(?:pin ?(?:code)?|पिन ?कोड|பின் ?கோடு|zip)\D{0,12}(\d{3,8})(?!\d)", t, re.I) or re.search(r"(?<!\d)(\d{5}|\d{7})(?!\d)", t)
    return None, (m.group(1) if m else None)


CITIES = "Mumbai|Delhi|New Delhi|Bengaluru|Bangalore|Jaipur|Pune|Coimbatore|Lucknow|Hyderabad|Chennai|Patna"
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
STREET_NUMBER = re.compile(r"\d+(st|nd|rd|th)\s+(cross|main|floor|day|time|attempt|street|stage|phase|block|road|lane|a |b )")


def has_time(x):
    x = STREET_NUMBER.sub(" ", clean(x))                   # "4th floor" is not the 4th
    return bool(find_day(x, date(2026, 1, 1))[2] or find_slot(x)[0])


def parse_address(raw, expecting=None):
    """Pull line1, landmark and pincode out of a free-text address. No AI involved."""
    pin, bad = find_pincode(raw)
    t = re.sub(r"\s+", " ", raw.translate(DIGITS)).strip()
    t = OPEN_HOURS.sub(" ", WITH_COURIER.sub(" ", t))
    t = COME_THEN.sub(lambda m: " " if has_time(m.group()) and not TO_A_PLACE.search(m.group()) else m.group(), t).strip()
    parts = re.split(r"(?<=\w{3}[.!])\s+|(?<=।)\s*", t)
    while len(parts) > 1 and not re.search(r"\d", parts[0]) and any(re.search(r"\d", x) for x in parts[1:]):
        parts.pop(0)                                       # drop "The address is wrong." before the real address
    t = TO_LABEL.sub("", " ".join(parts), count=1)
    t = only_the_place(t)
    for _ in range(2):
        t = LEAD.sub("", t, count=1)
        t = LEAD2.sub("", t, count=1)
    t = HOUSE_IS.sub("", t)
    t = PHONE.sub(" ", t)
    t = re.sub(r"[,.]?\s*(call|phone|mobile|contact|mob|ph)( me)?( on| at| no\.?| number)?\s*[:.-]?\s*(?=$|[,.])", " ", t, flags=re.I)
    if pin or bad:
        t = PIN_BIT.sub(lambda m: " " if re.sub(r"\D", "", m.group()) == (pin or bad) else m.group(), t)   # "Flat 1203" is not a pincode
    parts = re.split(r"(?<=\w{3}[.!])\s+|(?<=।)\s*|\s[.]\s+", t)   # drop "Deliver tomorrow evening" after the address
    t = " ".join(x for i, x in enumerate(parts) if x and (i == 0 or re.search(r"\d", x) or not has_time(x)))
    mark = None
    if m := MARK_BEFORE.search(t):
        mark, t = m.group(1), t[:m.start()] + ", " + t[m.end():]
    elif m := MARK_AFTER.search(t):
        mark, t = m.group(1), t[:m.start()] + ", " + t[m.end():]
    mark = re.sub(r"^\s*(near ?by|near|next to|opposite|opp\.?|behind|beside|close to)\s+", "", mark, flags=re.I).strip(" ,.-।") if mark else None
    t, mark = only_the_place(t), mark and only_the_place(mark)     # the pincode is gone now, so the ends have moved
    line = re.sub(r"(\s*,\s*)+", ", ", t).strip(" ,.-।:;")
    line = re.sub(rf"\s*,\s*({CITIES})$", "", line, flags=re.I)      # the city goes in its own field
    if expecting == "landmark" and not mark and line and len(line) > 2:
        mark, line = line, ""
    if len(re.findall(r"\w", line)) < 2 or ONLY_PLACE.fullmatch(line) or re.fullmatch(r"((my|mera|the|a|new|naya|correct|right|sahi|wrong|galat|incorrect|only|pin ?code|pin|code|address|send|to|it|was|मेरा|सही|गलत|पिन ?कोड)(?![a-z\u0900-\u097F])|sorry|sory|it is|is|hai|है|माफ कीजिए|माफ़ कीजिए|மன்னிக்கவும்|yes|no|and|,|\s)+", line, re.I):
        line = ""
    return line or None, mark, pin, bad


# Problems that people describe in public reviews of Indian couriers (docs/complaints_sources.md)
TROUBLE = {
    "not_received": re.compile(r"(show\w*|mark\w*|say\w*|said|status|updated?)\b.{0,25}(?<!not )(?<![a-z])delivered|(?<!not )(?<![a-z])delivered (dikha|bata|bol|likh|show|mark|kar diya|ho gaya)\w*|(दिखा|बता|लिख)\S*.{0,20}डिलीवर्?ड|डिलीवर हो (गया|चुका)|डिलीवर्?ड.{0,15}(दिखा|बता|लिख)|டெலிவர்(ட்|ி ஆ)?( ஆயி| ஆகி)?\S*.{0,20}(காட்டு|வரல|கிடைக்கல)"
                               r"|otp\b.{0,30}(took|taken|le li\w*|liya|gave|given|diya|de di\w*|shared?)|(took|taken|gave|given|shared?|asked|liya|diya)\b.{0,20}\botp\b(?!.{0,12}\?)|(ओटीपी|otp).{0,20}(ले|दे|दिया|लिया)|(ஓடிபி|otp).{0,20}(வாங்|கொடு)"),
    "paid": re.compile(r"(?<!is )(?<!was )(?<!make )(?<!can )(this|it|order|parcel|already)('?s| is| was)? (a |already )*(pre ?-?paid|paid)(?! (link|possible|option))|(i|i've|we|have|had|already)( have)?( already)? paid|prepaid (tha|thi|hai|order (hai|tha))|(paise|paisa|payment|pese) (\w+ ){0,3}(de di\w*|ho gay\w*|ho chuk\w*|kar di\w*|kar chuk\w*|done)"
                       r"|(पैसे|पैसा|पेमेंट|भुगतान) (\S+ )?(दे|भर|कर|हो) (दि|चुक|गय)\S*|प्रीपेड (है|था)|(பணம்|காசு|பேமெண்ட்) (\S+ )?(கட்டி|பண்ணி|கொடுத்து)(ட்ட|விட்ட)\S*"),
    "courier": re.compile(r"(?<![a-z])rude\w*|misbehav\w*|bad ?tam[ie]+z\w*|shout\w*|(ask\w*|told|tell\w*|want\w*|call\w*) (me|us) to (come|collect|pick|go|meet)|khud (aake|aa ?ke|aakar|aa ?kar|jaake|jaakar|ja ?kar) (le|lo|lena)|(refus\w*|not|n't|won'?t|nahi+n?|nhi)\b.{0,25}(upstairs|upar|come up|doorstep|to my door|to the door)"
                          r"|(ask\w*|want\w*|demand\w*|took) (rs\.? ?)?\d+ (more|extra)|(extra|zyada|jyada|more|50|100|200) (money|paise|paisa|charge|cash|amount|rs|rupees|rupaye)\b.{0,20}(ask|demand|maang|mang|took|liya|liye)|(ask\w*|demand\w*|maang\w*|mang\w*|took|charg\w*)\b.{0,15}(extra|more money|zyada|jyada|bribe|a tip)|(?<![a-z])complain\w*|shikaya?t"
                          r"|बदतमीज|शिकायत|(एक्स्ट्रा|ज्यादा|अतिरिक्त) (पैसे|पैसा|रुपये|चार्ज).{0,15}(मांग|माँग|लिए)|(खुद|आप) आकर ले|(கூடுதல்|எக்ஸ்ட்ரா|அதிக|அதிகமா) (பணம்|காசு).{0,15}கேட்ட|புகார்|மரியாதை இல்ல|நீங்களே வந்து"),
}
PAST = re.compile(r"(?<![a-z])(came|called|missed call|marked|tried|was|were|did|closed)(?![a-z])|(aaya|aaye|aya|gaya|kiya|likha|bola|bheja) (tha|the)(?![a-z])|likh diya|(आया|आए|किया|लिखा) (था|थे)|लिख दिया|வந்தீங்க|வந்தார்|பண்ணீங்க")


ASKS = re.compile(r"(?<![a-z])(come|send|bring|deliver|bhej\w*|bhijwa\w*|aana|aao|aaiye|aa ?jao|la ?do|laana|le ?aa\w*)(?![a-z])|भेज|आना|आइए|आओ|ला दो|अनुप्ப|அனுப்ப|கொண்டு|வாங்க")


def drop_the_past(t):
    """"You came at 10 at night. Come tomorrow morning": only the second part is a wish."""
    parts = re.split(r"(?:[.!?;।\n]+|,)\s*", t)
    timed = [p for p in parts if has_time(p)]
    wishes = [p for p in timed if not PAST.search(p)]
    if len(wishes) > 1:                                    # "send it on Friday, tomorrow is a wedding here"
        days = {p: find_day(clean(p), date(2026, 1, 1))[0] for p in wishes}
        asked = [p for p in wishes if days[p] and ASKS.search(p)]
        if len(asked) == 1:
            wishes = [p for p in wishes if p == asked[0] or not days[p] or days[p] == days[asked[0]]]
    return " , ".join(p for p in parts if p not in timed or p in wishes) if wishes and len(wishes) < len(timed) else t


HUMAN = re.compile(r"(connect|transfer|put) me (to|through)|customer (support|service)(?! (is|was))|(real|actual|live) (person|human|agent|people)|give me (a |an |some )?(person|human|someone)|(no|not|n't want|stop|enough|without) (\w+ )?(a |the |this |your )?(bots?|robots?|machine|automated)(?![a-z])|(bots?|robots?|machine) (se|ko) (baat )?(nahi+n?|nhi)|बॉट|रोबोट|(talk|speak|connect)\s+(me\s+)?(to|with)\s+(a |an |some|your |the |any )?(senior |supervisor|boss|human|person|agent|someone|executive|real|manager)|customer care|call me( back)?(?! before)|(?<![a-z])(human|agent|executive)(?![a-z])"
                   r"|(kisi|insaan|agent) se baat|baat kar(ni|wa|a)|call karo(?! aane)|(किसी|इंसान|एजेंट) से बात|बात कर(नी|ा|वा)|மனிதர\S*|பேச வேண்டும்|பேசணும்|அழையுங்கள்")
WRONG_NUMBER = re.compile(r"wrong (number|person)|not (my|the right) number|^(i am|i'm|this is) not (?!there|here|home|at|in|available|able|sure|going|interested)\w+\W*$|galat number|गलत नंबर|தவறான எண்|ராங் நம்பர்")
GOT = re.compile(r"already (got|received|delivered|picked|collected|taken)|(got|received) (it|the (parcel|order|package))( already| yesterday| today)?|mil (gaya|gya|chuka)|मिल (गया|चुका)|கிடைத்து?விட்டது|வந்துவிட்டது|வாங்கிவிட்டேன்")
FAKE = re.compile(r"(no ?one|nobody|no body|did ?n[o']?t|never|no (delivery|courier|call))\s*(\w+\s+)?(came|come|called|call|visited|rang|reach\w*|attempt\w*)"
                  r"|(koi|courier|delivery boy)\s*(\w+\s*)?(nahi+n?|nhi)\s*(aaya|aya|aata)|(i was|main) (at )?home|ghar (pe|par) hi (tha|thi)|call (hi )?(nahi+n?|nhi) (aaya|aya|kiya)|jhoo?th|fake|lying"
                  r"|कोई (\S+ )?नहीं आया|घर (पर|पे) (ही )?(था|थी)|कॉल नहीं|झूठ|யாரும் வரவில்லை|வீட்டில்(தான்)? இருந்தேன்|யாரும் அழைக்கவில்லை")
NOT_HOME = re.compile(r"(nahi+n?|nhi|नहीं|not|n't|wasn)\s*(\w+\s*)?(tha|thi|था|थी|at home|home)|ghar pe nahi")
ITEM = re.compile(r"(what|which) (is|was|order|item|product|parcel|package|one)\b(?!.*(score|time|price|amount))|what'?s in|is it (a |the )?\w+ (one )?or |colou?r|which size|what size|kaun ?sa (rang|size)|kya (hai|cheez|order|saman)|kaun ?sa order|kis cheez|क्या (है|सामान|ऑर्डर)|कौन सा|என்ன (பொருள்|ஆர்டர்|பார்சல்)|எந்த ஆர்டர்")
AMOUNT = re.compile(r"how much|(delivery|extra|shipping|cod) (charge|fee)s?|what.*(price|amount|cost)|kitn[ae]|कितन|எவ்வளவு|evlo")
WHEN = re.compile(r"when (will|is|are|do|can)|kab (aa|tak|mil|de)|कब|எப்போது|eppo|where is my|kahan? hai|कहाँ है|எங்கே")
OFFTOPIC = rx("cricket", "match", "score", "weather", "recommend\\w*", "movies?", "joke", "ipl", "song", "phone batao", "good phone", "accha? phone",
              "politics", "who won", "kaun jeeta", "मैच", "क्रिकेट", "मौसम", "जीता", "மேட்ச", "கிரிக்கெட", "ஜெயித்த\\S*", "வானிலை")
NOTE = re.compile(r"(call|phone|ring) (me )?before (coming|delivery|you come)|call before|aane se pehle (call|phone)|pehle (call|phone) kar\w*|आने से पहले|வருவதற்கு முன்"
                  r"|(give|leave|keep|hand)\w* (it )?(with|to|at) (the )?(security|guard|watchman|neighbou?rs?|reception|gate|wife|husband|mother|father|son|daughter|brother|sister)"
                  r"|(my |mera |meri )?(room ?mate|friend|flat ?mate|brother|sister|wife|husband|mother|father|mom|dad|neighbou?r|bhai|dost|mummy|papa)( can| will| to| could)? (collect|receive|take|pick|le leg\w*|le lenge)\w*|can (my |a )?(\w+ )(collect|receive|take|pick)\w*( it)?"
                  r"|(mere |meri |my )?(bhai|behen|dost|room ?mate|mummy|papa|biwi|wife|husband) ko (de|dena)\w*( de\w*)?"
                  r"|(guard|security|watchman|padosi|neighbou?r) (ko|ke paas) (de|rakh|chhod)\w*|गार्ड|पड़ोसी|பக்கத்து வீட்டில்|வாட்ச்மேன்")


def understand(raw: str, today: date, asked: str | None = None) -> Understanding:
    t = clean(raw)
    u = Understanding(text=raw, lang=detect_lang(t))
    if STOP_ONLY.fullmatch(t) or STOP_MSG.search(t):
        u.stop = True
        return u

    u.doubt = bool(DOUBT.search(t))
    u.abuse = bool(ABUSE.search(DOUBT.sub(" ", t)))        # "is this a scam?" is a fair question, "scam company!" is not
    u.promise = bool(PROMISE.search(t))
    u.human, u.wrong_number, u.already_got = (bool(p.search(t)) for p in (HUMAN, WRONG_NUMBER, GOT))
    u.fake_attempt = bool(FAKE.search(t)) and not NOT_HOME.search(t)
    u.trouble = next((k for k, p in TROUBLE.items() if p.search(t)), None)
    if m := NOTE.search(t):
        u.note = m.group(0)

    about_order = NOT_THAT_DAY.sub(" ", OR_CANCEL.sub(" ", t))   # "send it tomorrow or I cancel" is a request to send it
    u.never_ordered = bool(NEVER.search(t)) or bool(NOT_DONE.search(t) and not ABOUT_COURIER.search(t))
    not_cancel = bool(NOT_CANCEL.search(t))
    u.rto = (u.never_ordered or bool(RETURN.search(about_order))) and not not_cancel
    if u.promise and not u.never_ordered and re.search(r"if|do toh|to(h)? (le|lunga)|दो तो|கொடுத்தால்|phir|unless|then", t):
        u.rto = False                                      # "give a discount or I return it" is bargaining, not a decision
    lacks_cash = bool(CASH_LACK.search(t))
    pay = COURIER_HAD_NO.sub(" ", t)                        # "the courier had no UPI" says nothing about the customer
    u.prepaid = bool(ONLINE.search(pay)) and not NO_ONLINE.search(pay) and not (u.rto and not lacks_cash)
    u.prepaid = u.prepaid and u.trouble != "paid"
    u.no_cash = bool(NO_MONEY.search(t)) and not u.prepaid and not u.rto
    u.cash = bool(CASH_WANT.search(t) or NO_ONLINE.search(pay)) and not lacks_cash and not u.prepaid
    u.damaged = bool(DAMAGED.search(t))
    u.wants_it = (bool(WANTS.search(t) or FAMILY_ORDER.search(t)) or not_cancel) and not u.rto

    # Address first: a pincode or house number must not be read as a date or a time.
    about_address = asked in ("address", "house", "landmark", "pincode") and not (u.rto or u.prepaid)
    pin, bad = find_pincode(raw)
    u.address_talk = bool(ADDRESS_WORDS.search(WITH_COURIER.sub(" ", t)) or pin or bad) or about_address
    dt = drop_refused_day(drop_the_past(t))
    u.address_fine = bool(ADDRESS_FINE.search(t)) and not re.search(r"wrong|galat|incorrect|not (correct|right)|गलत|தவறு|\d{2,}", t)
    if re.search(r"wrong|galat|incorrect|not \d", t) and not (pin or bad) and len(t.split()) <= 14 and (m := HOUSE_FIX.search(t)):
        u.house_no = m.group(1)
        dt = re.sub(r"\d+\w*", " ", dt)
    elif u.address_talk and not u.address_fine:
        line, mark, u.pincode, u.bad_pincode = parse_address(raw, asked)
        dt = re.sub(r"\d{4,}", " ", dt)
        talks_house = bool(line and (re.search(r"\d", line) or u.pincode and STREET.search(clean(line)))) or asked in ("address", "house")
        if line and talks_house and not is_thanks(line) and not (LEAVE_IT.search(t) and not re.search(r"\d", line)) and not (u.yes or YES.fullmatch(clean(line)) or NO.fullmatch(clean(line))):
            line_day, _, n = find_day(clean(line), today)
            if not (n and len(line.split()) <= 6 and not re.search(r"\d", line)):
                u.line1 = line
        if mark and (u.pincode or u.bad_pincode or u.line1 or asked == "landmark" or len(mark) > 2):
            u.landmark = mark
        if u.line1:                                        # "2nd Cross", "Sector 12" are not dates
            dt = dt.replace(clean(u.line1), " ")

    dt = STREET_NUMBER.sub(" ", OPEN_HOURS.sub(" ", dt))   # "1st floor" and "open till 6" are not dates or wishes either
    u.day, far, n_days = find_day(dt, today)
    if n_days == 1 and ONLY_NOT.fullmatch(t):              # "not tomorrow" names a day, but not the one they want
        u.day, n_days = None, 0
    u.slot, slot_hits = find_slot(dt)
    u.flexible = bool(FLEXIBLE.search(t)) and not u.rto
    u.earliest = bool(EARLIEST.search(t)) and not u.rto and not u.day
    u.extra = {"too_far": far, "days": n_days, "slots": len(slot_hits)}

    u.yes = bool(YES.search(t)) and not NO.search(t)
    if asked in ("address", "house") and LEAVE_IT.search(t) and not u.line1:
        u.address_fine = True                              # "no, leave it": the old address stays
    no_problem = re.sub(r"^no (problem|issues?|worries)|^koi (baat|dikkat) nahi+n?|^कोई बात नहीं", " ", t)
    if no_problem != t and not NO.search(no_problem.strip()):
        u.yes = True                                       # "no problem" agrees
        t = no_problem.strip()
    u.no = bool(NO.search(t)) and not (u.day or u.slot or u.line1 or u.pincode) and not u.prepaid
    u.ask_item, u.ask_amount = bool(ITEM.search(t)), bool(AMOUNT.search(t))
    u.elsewhere = bool(ELSEWHERE.search(t)) and not (u.line1 or u.pincode)
    u.busy = bool(BUSY.search(t)) and not (u.day or u.slot or u.line1 or u.pincode or u.rto or u.prepaid)
    u.ask_when = bool(WHEN.search(t)) and not (u.day or u.slot)
    u.offtopic = bool(OFFTOPIC.search(t)) and not (u.slot or u.line1 or u.pincode or u.prepaid or u.rto)
    if u.offtopic:
        u.ask_item = u.ask_amount = u.ask_when = u.wants_it = False
        u.day = None                                       # "who won today?" is not a delivery day
    if u.no_cash and u.day == today and not u.slot:         # "no money right now" is not "come today"
        u.day = None
    return u


def needs_ai(u: Understanding) -> bool:
    """Send to the AI model only when rules are unsure and there is nothing private in it."""
    if u.stop or u.abuse or u.address_talk or u.offtopic:
        return False
    if u.extra.get("days", 0) > 1 or u.extra.get("slots", 0) > 1:
        return True                                        # two days or two times: which one?
    if u.rto and (u.day or u.slot or u.prepaid or u.wants_it):
        return True                                        # says two opposite things
    words = len(u.text.split())
    return not u.understood() or (words > 14 and not u.has_action())
