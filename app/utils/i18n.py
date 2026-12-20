"""Centralized translation loader and customer localization helpers (single source with translations.js)."""

import json
from pathlib import Path
import re

from fastapi import Request

SUPPORTED_LANGUAGES = ("en", "hi", "mr")
DEFAULT_LANGUAGE = "en"
LANG_COOKIE_NAME = "am_lang"

LANGUAGE_LABELS: dict[str, str] = {
    "en": "English",
    "hi": "हिंदी",
    "mr": "मराठी",
}

_TRANSLATIONS_JS_PATH = (
    Path(__file__).resolve().parent.parent / "static" / "customer" / "js" / "translations.js"
)


def _load_i18n_data() -> dict:
    raw_js = _TRANSLATIONS_JS_PATH.read_text(encoding="utf-8")
    start_marker = "/* <I18N_JSON_START> */"
    end_marker = "/* <I18N_JSON_END> */"
    start = raw_js.index(start_marker) + len(start_marker)
    end = raw_js.index(end_marker, start)
    return json.loads(raw_js[start:end].strip())


_I18N_DATA: dict = _load_i18n_data()
TRANSLATIONS: dict[str, dict[str, str]] = _I18N_DATA["ui"]
CATEGORY_TRANSLATIONS: dict[str, dict[str, str]] = _I18N_DATA["categories"]
BANNER_TRANSLATIONS: dict[str, dict[str, str]] = _I18N_DATA["banners"]
PRODUCT_TRANSLATIONS: dict[str, dict[str, str]] = _I18N_DATA["products"]

_BANNER_REVERSE_INDEX: dict[str, dict[str, str]] = {}
for _en_key, _variants in BANNER_TRANSLATIONS.items():
    _record = {
        "en": _en_key,
        "hi": _variants.get("hi", _en_key),
        "mr": _variants.get("mr", _en_key),
    }
    for _variant_text in (_en_key, _variants.get("hi"), _variants.get("mr")):
        if _variant_text and str(_variant_text).strip():
            _BANNER_REVERSE_INDEX[str(_variant_text).strip().lower()] = _record


_BACKEND_EXACT_MESSAGES: dict[str, dict[str, str]] = {
    "Online payment is temporarily unavailable. Please choose Cash on Delivery.": {
        "hi": "ऑनलाइन भुगतान अस्थायी रूप से अनुपलब्ध है। कृपया कैश ऑन डिलीवरी चुनें।",
        "mr": "ऑनलाइन पेमेंट तात्पुरते उपलब्ध नाही. कृपया कॅश ऑन डिलिव्हरी निवडा.",
    },
    "Your shopping cart is empty.": {
        "hi": "आपका शॉपिंग कार्ट खाली है।",
        "mr": "तुमचे शॉपिंग कार्ट रिकामे आहे.",
    },
    "Some items exceed available stock or are unavailable.": {
        "hi": "कुछ उत्पाद उपलब्ध स्टॉक से अधिक हैं या उपलब्ध नहीं हैं।",
        "mr": "काही उत्पादने उपलब्ध स्टॉकपेक्षा जास्त आहेत किंवा अनुपलब्ध आहेत.",
    },
    "Selected delivery address not found.": {
        "hi": "चयनित डिलीवरी पता नहीं मिला।",
        "mr": "निवडलेला डिलिव्हरी पत्ता सापडला नाही.",
    },
    "Cart item not found.": {
        "hi": "कार्ट आइटम नहीं मिला।",
        "mr": "कार्टमधील वस्तू सापडली नाही.",
    },
    "Product not found or currently unavailable.": {
        "hi": "उत्पाद नहीं मिला या फिलहाल अनुपलब्ध है।",
        "mr": "उत्पादन सापडले नाही किंवा सध्या अनुपलब्ध आहे.",
    },
    "Product not found.": {
        "hi": "उत्पाद नहीं मिला।",
        "mr": "उत्पादन सापडले नाही.",
    },
    "Category not found.": {
        "hi": "श्रेणी नहीं मिली।",
        "mr": "श्रेणी सापडली नाही.",
    },
    "Order not found.": {
        "hi": "ऑर्डर नहीं मिला।",
        "mr": "ऑर्डर सापडली नाही.",
    },
    "Support ticket not found.": {
        "hi": "सहायता टिकट नहीं मिला।",
        "mr": "मदत तिकीट सापडले नाही.",
    },
    "Selected order was not found in your account.": {
        "hi": "चयनित ऑर्डर आपके खाते में नहीं मिला।",
        "mr": "निवडलेली ऑर्डर तुमच्या खात्यात सापडली नाही.",
    },
    "Closed support tickets cannot receive new replies. Please create a new ticket.": {
        "hi": "बंद किए गए सहायता टिकट पर नया उत्तर नहीं जोड़ा जा सकता। कृपया नया टिकट बनाएं।",
        "mr": "बंद केलेल्या मदत तिकिटावर नवीन उत्तर पाठवता येत नाही. कृपया नवीन तिकीट तयार करा.",
    },
    "Address not found.": {
        "hi": "पता नहीं मिला।",
        "mr": "पत्ता सापडला नाही.",
    },
    "Customer account not found.": {
        "hi": "ग्राहक खाता नहीं मिला।",
        "mr": "ग्राहक खाते सापडले नाही.",
    },
    "Item not found in wishlist.": {
        "hi": "इच्छा-सूची में उत्पाद नहीं मिला।",
        "mr": "विशलिस्टमध्ये वस्तू सापडली नाही.",
    },
    "Invalid email or password.": {
        "hi": "अमान्य ईमेल या पासवर्ड।",
        "mr": "अवैध ईमेल किंवा पासवर्ड.",
    },
    "Your account has been deactivated. Contact support.": {
        "hi": "आपका खाता निष्क्रिय कर दिया गया है। सहायता से संपर्क करें।",
        "mr": "तुमचे खाते निष्क्रिय केले गेले आहे. कृपया मदतीसाठी संपर्क साधा.",
    },
    "This account is registered as a Shopkeeper. Please sign in via the Shopkeeper Portal.": {
        "hi": "यह खाता दुकानदार के रूप में पंजीकृत है। कृपया दुकानदार पोर्टल से लॉगिन करें।",
        "mr": "हे खाते दुकानदार म्हणून नोंदणीकृत आहे. कृपया दुकानदार पोर्टलवरून लॉगिन करा.",
    },
    "An account with this email already exists.": {
        "hi": "इस ईमेल के साथ पहले से एक खाता मौजूद है।",
        "mr": "या ईमेलसह आधीपासूनच खाते अस्तित्वात आहे.",
    },
    "An account with this mobile number already exists.": {
        "hi": "इस मोबाइल नंबर के साथ पहले से एक खाता मौजूद है।",
        "mr": "या मोबाईल नंबरसह आधीपासूनच खाते अस्तित्वात आहे.",
    },
    "Invalid or expired OTP.": {
        "hi": "अमान्य या समय-सीमा समाप्त OTP।",
        "mr": "अवैध किंवा कालबाह्य OTP.",
    },
    "OTP has expired. Please request a new one.": {
        "hi": "OTP की समय-सीमा समाप्त हो गई है। कृपया नया OTP अनुरोध करें।",
        "mr": "OTP कालबाह्य झाला आहे. कृपया नवीन OTP मागवा.",
    },
    "Maximum OTP attempts exceeded. Please request a new OTP.": {
        "hi": "अधिकतम OTP प्रयास पूरे हो गए। कृपया नया OTP अनुरोध करें।",
        "mr": "OTP चे कमाल प्रयत्न पूर्ण झाले. कृपया नवीन OTP मागवा.",
    },
    "Invalid OTP code.": {
        "hi": "अमान्य OTP कोड।",
        "mr": "अवैध OTP कोड.",
    },
    "Unsupported OTP purpose.": {
        "hi": "असमर्थित OTP उद्देश्य।",
        "mr": "असमर्थित OTP हेतू.",
    },
    "Current password is incorrect.": {
        "hi": "वर्तमान पासवर्ड गलत है।",
        "mr": "सध्याचा पासवर्ड चुकीचा आहे.",
    },
    "This mobile number is already linked to another account.": {
        "hi": "यह मोबाइल नंबर पहले से किसी अन्य खाते से जुड़ा है।",
        "mr": "हा मोबाईल नंबर आधीपासूनच दुसऱ्या खात्याशी जोडलेला आहे.",
    },
    "Authentication required. Please log in as a customer.": {
        "hi": "प्रमाणीकरण आवश्यक है। कृपया ग्राहक के रूप में लॉगिन करें।",
        "mr": "लॉगिन आवश्यक आहे. कृपया ग्राहक म्हणून लॉगिन करा.",
    },
    "Invalid or missing CSRF token.": {
        "hi": "अमान्य या अनुपस्थित CSRF टोकन।",
        "mr": "अवैध किंवा गहाळ CSRF टोकन.",
    },
    "Invalid webhook signature.": {
        "hi": "अमान्य वेबहुक हस्ताक्षर।",
        "mr": "अवैध वेबहुक स्वाक्षरी.",
    },
    "Payment order reference mismatch.": {
        "hi": "भुगतान ऑर्डर संदर्भ मेल नहीं खाता।",
        "mr": "पेमेंट ऑर्डर संदर्भ जुळत नाही.",
    },
    "Razorpay payment signature verification failed.": {
        "hi": "Razorpay भुगतान हस्ताक्षर सत्यापन विफल रहा।",
        "mr": "Razorpay पेमेंट स्वाक्षरी पडताळणी अयशस्वी झाली.",
    },
    "Duplicate payment transaction ID detected.": {
        "hi": "डुप्लिकेट भुगतान लेनदेन ID का पता चला।",
        "mr": "डुप्लिकेट पेमेंट व्यवहार ID आढळला.",
    },
    "Razorpay test credentials are not configured in environment variables.": {
        "hi": "Razorpay क्रेडेंशियल कॉन्फ़िगर नहीं हैं।",
        "mr": "Razorpay क्रेडेन्शियल्स कॉन्फिगर केलेले नाहीत.",
    },
    "Use /api/payments/razorpay/create-order for online payments.": {
        "hi": "ऑनलाइन भुगतान के लिए ऑनलाइन भुगतान विकल्प का उपयोग करें।",
        "mr": "ऑनलाइन पेमेंटसाठी ऑनलाइन पेमेंट पर्याय वापरा.",
    },
    "Cart cleared.": {
        "hi": "कार्ट खाली कर दिया गया।",
        "mr": "कार्ट रिकामे केले गेले.",
    },
    "Logged out successfully.": {
        "hi": "सफलतापूर्वक लॉगआउट हो गया।",
        "mr": "यशस्वीरित्या लॉगआउट झाले.",
    },
    "Login successful.": {
        "hi": "लॉगिन सफल रहा।",
        "mr": "लॉगिन यशस्वी झाले.",
    },
    "Registration successful. Please verify your email using the OTP sent to your inbox.": {
        "hi": "पंजीकरण सफल रहा। कृपया अपने इनबॉक्स में भेजे गए OTP से अपना ईमेल सत्यापित करें।",
        "mr": "नोंदणी यशस्वी झाली. कृपया तुमच्या ईमेलवर पाठवलेल्या OTP ने ईमेल सत्यापित करा.",
    },
    "Email verified successfully.": {
        "hi": "ईमेल सफलतापूर्वक सत्यापित हो गया।",
        "mr": "ईमेल यशस्वीरित्या सत्यापित झाला.",
    },
    "If an account exists for that email, a new OTP has been sent.": {
        "hi": "यदि उस ईमेल से खाता जुड़ा है, तो एक नया OTP भेज दिया गया है।",
        "mr": "या ईमेलवर खाते असल्यास नवीन OTP पाठवला आहे.",
    },
    "If your email is registered, a password reset OTP has been sent.": {
        "hi": "यदि आपका ईमेल पंजीकृत है, तो पासवर्ड रीसेट OTP भेज दिया गया है।",
        "mr": "तुमचा ईमेल नोंदणीकृत असल्यास पासवर्ड रीसेट OTP पाठवला आहे.",
    },
    "Password reset successful. You can now log in.": {
        "hi": "पासवर्ड रीसेट सफल रहा। अब आप लॉगिन कर सकते हैं।",
        "mr": "पासवर्ड रीसेट यशस्वी झाले. तुम्ही आता लॉगिन करू शकता.",
    },
    "Password changed successfully.": {
        "hi": "पासवर्ड सफलतापूर्वक बदल दिया गया।",
        "mr": "पासवर्ड यशस्वीरित्या बदलला आहे.",
    },
    "Address deleted.": {
        "hi": "पता हटा दिया गया।",
        "mr": "पत्ता काढून टाकला आहे.",
    },
    "This order can no longer be cancelled because it has entered processing or a later stage.": {
        "hi": "यह ऑर्डर अब रद्द नहीं किया जा सकता क्योंकि यह प्रोसेसिंग या उसके बाद के चरण में पहुंच चुका है।",
        "mr": "ही ऑर्डर प्रक्रिया किंवा पुढील टप्प्यात गेल्यामुळे आता रद्द करता येणार नाही.",
    },
    "Returns can only be requested for delivered orders.": {
        "hi": "रिटर्न केवल डिलीवर किए गए ऑर्डर के लिए ही मांगा जा सकता है।",
        "mr": "परतावा फक्त डिलिव्हर झालेल्या ऑर्डरसाठीच मागता येतो.",
    },
    "This product was purchased under a Non-Returnable policy and cannot be returned.": {
        "hi": "यह उत्पाद नॉन-रिटर्नेबल नीति के अंतर्गत खरीदा गया था और इसे वापस नहीं किया जा सकता।",
        "mr": "हे उत्पादन परत न करण्यायोग्य धोरणाअंतर्गत खरेदी केले होते आणि ते परत करता येणार नाही.",
    },
    "An active return request already exists for this order item.": {
        "hi": "इस ऑर्डर आइटम के लिए पहले से एक सक्रिय रिटर्न अनुरोध मौजूद है।",
        "mr": "या ऑर्डर वस्तूसाठी आधीपासून एक सक्रिय परतावा विनंती अस्तित्वात आहे.",
    },
    "All purchased units of this item have already been returned.": {
        "hi": "इस आइटम की सभी खरीदी गई इकाइयाँ पहले ही वापस की जा चुकी हैं।",
        "mr": "या वस्तूची सर्व खरेदी केलेली प्रमाणे आधीच परत केली आहेत.",
    },
    "Return request not found.": {
        "hi": "रिटर्न अनुरोध नहीं मिला।",
        "mr": "परतावा विनंती सापडली नाही.",
    },
}


def normalize_language(lang: str | None) -> str:
    """Return validated supported language code, defaulting to English."""
    cleaned = (lang or "").strip().lower()
    if cleaned in SUPPORTED_LANGUAGES:
        return cleaned
    return DEFAULT_LANGUAGE


def get_request_language(request: Request) -> str:
    """Resolve active UI language from X-Language header or am_lang cookie."""
    header_lang = request.headers.get("x-language")
    if header_lang and header_lang.strip().lower() in SUPPORTED_LANGUAGES:
        return header_lang.strip().lower()
    return normalize_language(request.cookies.get(LANG_COOKIE_NAME))


def translate(key: str, lang: str = DEFAULT_LANGUAGE, **kwargs) -> str:
    """Lookup localized UI string cleanly without altering database identifiers."""
    code = normalize_language(lang)
    text = TRANSLATIONS.get(code, {}).get(key) or TRANSLATIONS[DEFAULT_LANGUAGE].get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def translate_category(name: str | None, lang: str = DEFAULT_LANGUAGE) -> str:
    """Translate known storefront categories, falling back to original database name."""
    raw = name or ""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not raw.strip():
        return raw
    entry = CATEGORY_TRANSLATIONS.get(raw.strip().lower())
    return (entry or {}).get(code) or raw


def translate_banner(text: str | None, lang: str = DEFAULT_LANGUAGE) -> str:
    """Translate known promotional banner strings across EN/HI/MR, falling back cleanly."""
    raw = text or ""
    trimmed = raw.strip()
    code = normalize_language(lang)
    if not trimmed:
        return raw
    entry = BANNER_TRANSLATIONS.get(trimmed)
    if entry:
        return trimmed if code == DEFAULT_LANGUAGE else (entry.get(code) or raw)
    rev = _BANNER_REVERSE_INDEX.get(trimmed.lower())
    if rev:
        return rev.get(code) or raw
    return raw


def translate_product_name(name: str | None, lang: str = DEFAULT_LANGUAGE) -> str:
    """Translate known catalog product names while preserving unknown custom names."""
    raw = name or ""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not raw.strip():
        return raw
    entry = PRODUCT_TRANSLATIONS.get(raw.strip().lower())
    return (entry or {}).get(code) or raw


def translate_product_short_desc(
    short_desc: str | None, product_name: str | None, lang: str = DEFAULT_LANGUAGE
) -> str:
    """Translate known product short description patterns with safe original fallback."""
    raw = short_desc or ""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not raw.strip():
        return raw
    m = re.match(r"^Authentic (.+) from Apna Market\.$", raw.strip())
    if m:
        p_name = translate_product_name(product_name or m.group(1), code)
        if code == "hi":
            return f"Apna Market से असली {p_name}।"
        return f"Apna Market कडील अस्सल {p_name}."
    return raw


def translate_product_desc(
    desc: str | None,
    product_name: str | None,
    category_name: str | None,
    lang: str = DEFAULT_LANGUAGE,
) -> str:
    """Translate known product description patterns with safe original fallback."""
    raw = desc or ""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not raw.strip():
        return raw
    m = re.match(r"^Quality checked (.+) in ([^.]+)\. Fast doorstep delivery\.$", raw.strip())
    if m:
        p_name = translate_product_name(product_name or m.group(1), code)
        c_name = translate_category(category_name or m.group(2), code)
        if code == "hi":
            return f"{c_name} श्रेणी में गुणवत्ता-जाँचा गया {p_name}। तेज़ होम डिलीवरी।"
        return f"{c_name} श्रेणीतील गुणवत्ता-तपासलेले {p_name}. जलद घरपोच डिलिव्हरी."
    return raw


def build_client_i18n_bundle(lang: str = DEFAULT_LANGUAGE) -> dict[str, str]:
    """Return JS runtime translation dictionary cleanly serialized for client scripts."""
    code = normalize_language(lang)
    en_dict = TRANSLATIONS[DEFAULT_LANGUAGE]
    lang_dict = TRANSLATIONS.get(code, en_dict)
    return {
        k: lang_dict.get(k, v)
        for k, v in en_dict.items()
        if k.startswith("js.")
    }


def localize_api_message(message: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Translate known backend error/success messages while preserving product names and numbers."""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not message:
        return message

    exact = _BACKEND_EXACT_MESSAGES.get(message, {}).get(code)
    if exact:
        return exact

    min_match = re.match(r"^Minimum order amount is (₹[\d,]+(?:\.\d{2})?)\.$", message)
    if min_match:
        amount = min_match.group(1)
        if code == "hi":
            return f"न्यूनतम ऑर्डर राशि {amount} है।"
        return f"किमान ऑर्डर रक्कम {amount} आहे."

    m_stock_named = re.match(r"^Only (\d+) unit\(s\) of '(.+)' available in stock\.$", message)
    if m_stock_named:
        cnt, name = m_stock_named.groups()
        p_name = translate_product_name(name, code)
        if code == "hi":
            return f"'{p_name}' की केवल {cnt} इकाई स्टॉक में उपलब्ध है।"
        return f"'{p_name}' ची फक्त {cnt} संख्या स्टॉकमध्ये उपलब्ध आहे."

    m_stock = re.match(r"^Only (\d+) unit\(s\) available in stock\.$", message)
    if m_stock:
        cnt = m_stock.group(1)
        if code == "hi":
            return f"स्टॉक में केवल {cnt} इकाई उपलब्ध है।"
        return f"स्टॉकमध्ये फक्त {cnt} संख्या उपलब्ध आहे."

    m_oos = re.match(r"^'(.+)' is currently out of stock\.$", message)
    if m_oos:
        p_name = translate_product_name(m_oos.group(1), code)
        if code == "hi":
            return f"'{p_name}' फिलहाल स्टॉक में नहीं है।"
        return f"'{p_name}' सध्या स्टॉकमध्ये उपलब्ध नाही."

    m_unavail = re.match(r"^Product '(.+)' is no longer available\.$", message)
    if m_unavail:
        p_name = translate_product_name(m_unavail.group(1), code)
        if code == "hi":
            return f"उत्पाद '{p_name}' अब उपलब्ध नहीं है।"
        return f"उत्पादन '{p_name}' आता उपलब्ध नाही."

    m_insuff = re.match(r"^Insufficient stock for '(.+)'\.$", message)
    if m_insuff:
        p_name = translate_product_name(m_insuff.group(1), code)
        if code == "hi":
            return f"'{p_name}' के लिए पर्याप्त स्टॉक उपलब्ध नहीं है।"
        return f"'{p_name}' साठी पुरेसा स्टॉक उपलब्ध नाही."

    m_cancel = re.match(r"^Order cannot be cancelled once status is '([a-z_]+)'\.$", message)
    if m_cancel:
        localized_st = translate(f"status.{m_cancel.group(1)}", code)
        if code == "hi":
            return f"ऑर्डर स्थिति '{localized_st}' होने के बाद इसे रद्द नहीं किया जा सकता।"
        return f"ऑर्डरची स्थिती '{localized_st}' झाल्यावर ती रद्द करता येत नाही."

    m_ret_win = re.match(r"^Return window of (\d+) day\(s\) has expired for this order\.$", message)
    if m_ret_win:
        days = m_ret_win.group(1)
        if code == "hi":
            return f"इस ऑर्डर के लिए {days} दिन की रिटर्न अवधि समाप्त हो चुकी है।"
        return f"या ऑर्डरसाठी {days} दिवसांचा परतावा कालावधी संपला आहे."

    m_ret_qty = re.match(r"^Invalid return quantity\. Maximum returnable quantity is (\d+)\.$", message)
    if m_ret_qty:
        mq = m_ret_qty.group(1)
        if code == "hi":
            return f"अमान्य रिटर्न मात्रा। अधिकतम {mq} इकाई वापस की जा सकती है।"
        return f"अवैध परतावा प्रमाण. कमाल {mq} वस्तू परत करता येतील."

    if "Too many requests" in message:
        if code == "hi":
            return "बहुत अधिक अनुरोध। कृपया कुछ समय बाद पुनः प्रयास करें।"
        return "खूप जास्त विनंत्या पाठवल्या आहेत. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा."

    return message


def localize_validation_error_msg(msg: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Localize common Pydantic validation error phrases for Hindi and Marathi."""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not msg:
        return msg

    cleaned = msg
    if cleaned.startswith("Value error, "):
        cleaned = cleaned[len("Value error, ") :]

    if "valid email address" in cleaned.lower():
        return (
            "कृपया मान्य ईमेल पता दर्ज करें।"
            if code == "hi"
            else "कृपया वैध ईमेल पत्ता प्रविष्ट करा."
        )
    if "Field required" in cleaned:
        return "यह फ़ील्ड आवश्यक है।" if code == "hi" else "हे फील्ड आवश्यक आहे."
    m_min_chars = re.search(r"at least (\d+) character", cleaned)
    if m_min_chars:
        n = m_min_chars.group(1)
        return (
            f"कम से कम {n} अक्षर आवश्यक हैं।"
            if code == "hi"
            else f"किमान {n} अक्षरे आवश्यक आहेत."
        )
    if "password" in cleaned.lower() and "match" in cleaned.lower():
        return "पासवर्ड मेल नहीं खाते।" if code == "hi" else "पासवर्ड जुळत नाहीत."
    return localize_api_message(cleaned, code)
