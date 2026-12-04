"""Russian and Uzbek: reading CIS business websites and writing to them.

Sellbird was built for English and French sites. Businesses in Uzbekistan,
Kazakhstan, Kyrgyzstan and Tajikistan write in Russian (Cyrillic), Uzbek in
Latin script ("Bosh shifokor") or Uzbek in Cyrillic ("Бош шифокор"). This
module holds what those languages need, as pure functions:

- which language a page or a message is in (``detect_language``),
- Cyrillic to Latin, so an address can be guessed from "Иванов"
  (``translit``),
- who a person is: "Иванова Мария Петровна", "Karimov Alisher Bahodirovich",
  "Петров А. А." (``split_cis_name``),
- whether a title is the decision maker: "Главный врач", "Bosh shifokor",
  "Директор", "Asoschisi" (``is_owner_title``, ``owner_rank``),
- people named on a page (``people_from_cis``),
- a reply that asks to stop: "Не пишите мне больше", "Boshqa yozmang",
  "Отпишите" (``opt_out``),
- the instruction that makes the Writer write in that language
  (``writer_language_rule``).

Language codes: "ru" (Russian), "uz" (Uzbek, Latin script), "uz-cyrl"
(Uzbek, Cyrillic script), "en" (anything else; Sellbird's default).
"""

from __future__ import annotations

import html as html_lib
import re
import unicodedata

LANGUAGES = ("ru", "uz", "uz-cyrl", "en")
LANGUAGE_NAMES = {"ru": "Russian", "uz": "Uzbek (Latin script)",
                  "uz-cyrl": "Uzbek (Cyrillic script)", "en": "English"}

# ── script and language ──────────────────────────────────────────────────

_CYRILLIC = re.compile(r"[Ѐ-ӿ]")
_LATIN = re.compile(r"[A-Za-z]")
# Letters only Uzbek Cyrillic uses (Russian has none of them).
_UZ_CYRL_LETTERS = re.compile(r"[ўқғҳЎҚҒҲ]")
# Uzbek Latin: o' and g' (with any of the apostrophes people type) and words
# that are Uzbek and not English, Russian transliteration or French.
_UZ_APOSTROPHE = "'’ʻʼ‘`"
_UZ_LATIN_MARKS = re.compile(
    rf"\b(?:[og][{_UZ_APOSTROPHE}]\w*|\w+[og][{_UZ_APOSTROPHE}]\w*|va|bilan|uchun|biz|bizning|haqida|"
    r"xizmat\w*|shifokor\w*|klinika\w*|markaz\w*|bo'?yicha|kerak|yoki|emas|hamda|qabul\w*|"
    r"bosh|sahifa|aloqa|manzil|telefon raqam\w*|mutaxassis\w*|davolash|tibbiy|dorixona\w*|"
    r"ish vaqti|biz haqimizda|batafsil|yangiliklar|ro'yxat\w*|rahbar\w*)\b", re.I)
_HTML_LANG = re.compile(r"""(?is)<html\b[^>]*?\blang\s*=\s*["']?\s*([a-z]{2,3})(?:[-_]([a-z]{2,4}))?""")
_TAGS = re.compile(r"(?is)<(script|style|noscript)\b.*?</\1>|<[^>]+>")


def visible_text(html: str, limit: int = 60_000) -> str:
    """The words a visitor reads, roughly: no tags, scripts or styles."""
    text = _TAGS.sub(" ", (html or "")[:400_000])
    return re.sub(r"\s+", " ", html_lib.unescape(text))[:limit]


def text_language(text: str) -> str:
    """The language of a short text (an email, a reply, a Telegram message)."""
    text = text or ""
    cyr = len(_CYRILLIC.findall(text))
    lat = len(_LATIN.findall(text))
    if cyr and cyr >= lat * 0.5:
        return "uz-cyrl" if len(_UZ_CYRL_LETTERS.findall(text)) >= 2 else "ru"
    if lat:
        words = max(1, len(text.split()))
        marks = len(_UZ_LATIN_MARKS.findall(text))
        if marks >= 2 and marks / words >= 0.04:
            return "uz"
    return "en"


def detect_language(html: str) -> str:
    """The language a business's page is written in.

    The page's own words decide; the <html lang> attribute only breaks a
    tie, because CMS templates often say lang="en" over a Russian page.
    """
    text = visible_text(html)
    found = text_language(text)
    m = _HTML_LANG.search(html or "")
    declared = (m.group(1).lower(), (m.group(2) or "").lower()) if m else ("", "")
    if found == "en" and declared[0] == "uz":
        return "uz-cyrl" if declared[1] == "cyrl" else "uz"
    if found == "en" and declared[0] in ("ru", "kk", "ky", "tg"):
        return "ru"
    if found == "ru" and declared[0] == "uz":
        # An Uzbek site whose Cyrillic has no Uzbek-only letters in view.
        return "uz-cyrl"
    return found


def is_cis_language(lang: str) -> bool:
    return lang in ("ru", "uz", "uz-cyrl")


# ── Cyrillic to Latin ────────────────────────────────────────────────────

# Uzbek official romanisation for its letters, and the usual passport style
# for Russian ones (х as "x", which is how Uzbek addresses spell it:
# "xasanov@", "Xodjayev").
_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h", "і": "i", "ї": "yi", "є": "ye",
    "ң": "ng", "ө": "o", "ү": "u", "ұ": "u", "ә": "a", "һ": "h", "ҷ": "j", "ӣ": "i", "ӯ": "u",
}


def translit(text: str) -> str:
    """Cyrillic to Latin, keeping case ("Иванова" -> "Ivanova"); Uzbek Latin
    apostrophes dropped ("Oʻtkir" -> "Otkir"); everything else as it is."""
    out = []
    for ch in text or "":
        low = ch.lower()
        if low in _TRANSLIT:
            lat = _TRANSLIT[low]
            out.append(lat.capitalize() if ch != low and lat else lat)
        elif ch in _UZ_APOSTROPHE:
            continue
        else:
            out.append(ch)
    return "".join(out)


def ascii_name_part(value: str) -> str:
    """A name as it appears in an email address: Latin a-z only."""
    folded = unicodedata.normalize("NFKD", translit(value or ""))
    return re.sub(r"[^a-z]", "", "".join(c for c in folded if not unicodedata.combining(c)).lower())


# ── names ────────────────────────────────────────────────────────────────

# Patronymics: Russian (Петрович, Петровна, Ильинична) and Uzbek ("Bahodir
# o'g'li", "Bahodir qizi", Russianised "Bahodirovich").
_PATRONYMIC = re.compile(
    r"(?i)^(?:\w+(?:ович|евич|ьич|ич|овна|евна|ична|инична)|\w+(?:ovich|evich|yevich|ovna|evna|yevna|ichna))$")
_PATRONYMIC_WORD = re.compile(rf"(?i)^(?:o[{_UZ_APOSTROPHE}]?g[{_UZ_APOSTROPHE}]?li|qizi|ўғли|угли|ўгли|қизи|кизи)$")
# Surnames: the endings that make a word a family name in Russian and Uzbek.
_SURNAME = re.compile(
    r"(?i)^\w+(?:ов|ев|ёв|ова|ева|ёва|ин|ина|ын|ына|ский|ская|цкий|цкая|енко|ук|юк|ян|дзе|швили|"
    r"ов-\w+|"
    r"ov|ev|yev|ova|eva|yeva|in|ina|skiy|skaya|skii|tskiy|tskaya|enko|yan|dze)$")
_CIS_WORD = re.compile(rf"^[A-ZА-ЯЁЎҚҒҲ][a-zа-яёўқғҳ{_UZ_APOSTROPHE}]+(?:-[A-ZА-ЯЁЎҚҒҲ][a-zа-яёўқғҳ{_UZ_APOSTROPHE}]+)?$")
_CIS_CAPS = re.compile(rf"^[A-ZА-ЯЁЎҚҒҲ{_UZ_APOSTROPHE}]{{2,}}(?:-[A-ZА-ЯЁЎҚҒҲ]{{2,}})?$")
_INITIAL = re.compile(r"^[A-ZА-ЯЁЎҚҒҲ]\.$")
_INITIALS = re.compile(r"^([A-ZА-ЯЁЎҚҒҲ])\.\s?([A-ZА-ЯЁЎҚҒҲ])\.$")
_HONORIFIC = re.compile(r"(?i)^(?:д-р|др\.|доктор|проф\.|профессор|dr\.?|prof\.?|doktor|professor|"
                        r"г-н|г-жа|господин|госпожа|janob|xonim|хоним|жаноб)\s+")
_ACADEMIC_TAIL = re.compile(r"(?i)\s*,?\s*(?:к\.м\.н\.|д\.м\.н\.|т\.ф\.н\.|т\.ф\.д\.|phd|md)\.?\s*$")

# Words that are never a name, in the three languages: headings, nav, trades.
COMMON_WORDS = frozenset("""
о нас наши наш наша контакты услуги клиника клиники центр центра медицинский медицинская
медицинский врач врачи врача специалисты специалист руководство команда главная новости
акции цены отзывы запись записаться прием приём аптека аптеки сеть филиалы филиал
директор главный главная генеральный основатель учредитель владелец руководитель заведующий
заведующая отделение отделения кабинет лаборатория диагностика лечение здоровье семья семейная
фитнес клуб спорт тренер тренеры зал студия салон магазин компания группа холдинг ооо оао ао
чп ип мчж хк масъулияти чекланган жамияти ташкент тошкент самарканд бухара андижан фергана
наманган узбекистан ўзбекистон республика город улица район дом корпус
biz haqimizda bizning aloqa xizmatlar xizmat klinika klinikasi markaz markazi tibbiy
shifokor shifokorlar mutaxassis mutaxassislar rahbariyat jamoa asosiy yangiliklar narxlar
fikrlar qabul dorixona dorixonalar filial filiallar direktor bosh asoschi egasi rahbar
mudir bo'lim laboratoriya diagnostika davolash salomatlik oila fitnes klub sport murabbiy
zal studiya salon do'kon kompaniya guruh mchj xk aj toshkent tashkent samarqand buxoro
andijon farg'ona namangan o'zbekiston respublika shahar ko'cha tuman uy
""".split())


def _is_word(token: str) -> bool:
    return bool(_CIS_WORD.match(token) or _CIS_CAPS.match(token))


def _proper(token: str) -> str:
    """"ИВАНОВА" -> "Иванова"; mixed case is kept."""
    if _CIS_CAPS.match(token):
        return "-".join(p[:1] + p[1:].lower() for p in token.split("-"))
    return token


def _common(token: str) -> bool:
    low = token.lower().strip(".,")
    for ch in _UZ_APOSTROPHE:
        low = low.replace(ch, "'")
    return low in COMMON_WORDS


def split_cis_name(text: str) -> tuple[str, str] | None:
    """(first, last) for a Russian or Uzbek personal name, else None.

    Handles both orders ("Иванова Мария Петровна", "Мария Петровна
    Иванова", "Alisher Karimov", "Karimov Alisher Bahodir o'g'li"), all
    capitals ("ИВАНОВ ИВАН"), and initials ("Петров А. А.", "А.А. Петров"
    give first "А"). Names come back in their own script.
    """
    text = html_lib.unescape(text or "").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip(" ,-|–—:;")
    # "А.А. Петров" / "Петров А.А." -> separate initials.
    text = re.sub(r"\b([A-ZА-ЯЁЎҚҒҲ])\.([A-ZА-ЯЁЎҚҒҲ])\.", r"\1. \2.", text)
    if not re.search(r"(?:^|\s)[A-ZА-ЯЁЎҚҒҲ]\.$", text):
        text = text.rstrip(".")
    text = _HONORIFIC.sub("", text)
    text = _ACADEMIC_TAIL.sub("", text).strip(" ,")
    if not text or len(text) > 60 or any(c.isdigit() for c in text) or "@" in text:
        return None
    tokens = text.split()
    # Uzbek patronymic as two words: "Bahodir o'g'li" -> one marker.
    if len(tokens) >= 2 and _PATRONYMIC_WORD.match(tokens[-1]):
        tokens = tokens[:-2] + ["<patronymic>"]
    if not 2 <= len(tokens) <= 4:
        return None
    script_cyr = bool(_CYRILLIC.search(text))
    initials = [t for t in tokens if _INITIAL.match(t)]
    words = [t for t in tokens if not _INITIAL.match(t) and t != "<patronymic>"]
    if not words or any(not _is_word(t) for t in words) or any(_common(t) for t in words):
        return None
    if any(len(t.strip(".")) < 2 for t in words):
        return None
    patronymics = [t for t in words if _PATRONYMIC.match(t)]
    rest = [t for t in words if t not in patronymics]
    if initials:
        # "Петров А. А." or "А. А. Петров": one surname, initials for the rest.
        if len(rest) != 1 or len(initials) > 2:
            return None
        surname = rest[0]
        if not script_cyr and not _SURNAME.match(surname):
            return None
        return initials[0].rstrip("."), _proper(surname)
    if not rest or len(rest) > 2:
        return None
    if len(rest) == 1:
        return None                         # a patronymic needs a first name beside it
    a, b = rest
    a_sur, b_sur = bool(_SURNAME.match(a)), bool(_SURNAME.match(b))
    # Latin names without a CIS surname ending, a patronymic or the
    # surname-first order are left to Sellbird's own English parser.
    if not script_cyr and not (a_sur or b_sur or patronymics or "<patronymic>" in tokens):
        return None
    if a_sur and not b_sur:
        first, last = b, a                  # "Иванова Мария (Петровна)"
    elif b_sur and not a_sur:
        first, last = a, b                  # "Мария (Петровна) Иванова"
    elif patronymics and tokens.index(patronymics[0]) == len(tokens) - 1:
        first, last = b, a                  # "Rustamova Dilnoza Akmalovna": surname first
    else:
        first, last = a, b
    return _proper(first), _proper(last)


# ── titles ───────────────────────────────────────────────────────────────

# The person who decides, in Russian, Uzbek Latin and Uzbek Cyrillic. At a
# clinic that is the chief physician or the director; at a pharmacy the
# owner or the head of the chain; at a club the owner or the manager.
_OWNER_TITLE = re.compile(
    r"(?i)(?:^|[^\w])(?:"
    r"главн(?:ый|ая|ого) врач\w*|главврач\w*|генеральн(?:ый|ая) директор\w*|директор\w*|"
    r"основател\w*|соосновател\w*|учредител\w*|соучредител\w*|владел\w*|совладел\w*|"
    r"руководител\w*|президент\w*|управляющ(?:ий|ая)\w*|"
    r"bosh shifokor\w*|bosh vrach\w*|bosh direktor\w*|direktor\w*|asoschi\w*|ta[" + _UZ_APOSTROPHE + r"]?sischi\w*|"
    r"muassis\w*|egasi|rahbar\w*|boshqaruvchi\w*|prezident\w*|"
    r"бош шифокор\w*|бош врач\w*|бош директор\w*|асосчи\w*|таъсисчи\w*|муассис\w*|эгаси|"
    r"раҳбар\w*|рахбар\w*|бошқарувчи\w*)(?:$|[^\w])")
# Department heads: decide for their own department (endocrinology, the
# pharmacy counter), so they rank below the director but above staff.
_HEAD_TITLE = re.compile(
    r"(?i)(?:^|[^\w])(?:заведующ\w*|зав\.|руководитель отделения|медицинский директор|"
    r"начальник\w*|mudir\w*|bo[" + _UZ_APOSTROPHE + r"]?lim boshlig\w*|мудир\w*|бўлим бошлиғ\w*)(?:$|[^\w])")
_SUBORDINATE = re.compile(
    r"(?i)(?:^|[^\w])(?:заместител\w*|зам\.|помощник\w*|ассистент\w*|секретар\w*|"
    r"o[" + _UZ_APOSTROPHE + r"]?rinbosar\w*|yordamchi\w*|kotib\w*|ўринбосар\w*|ёрдамчи\w*|котиб\w*)(?:$|[^\w])")
_FORMER = re.compile(r"(?i)(?:^|[^\w])(?:бывш\w*|экс-|покойн\w*|sobiq|marhum\w*|собиқ|марҳум\w*)")
# Words that make a line read as a job title at all (staff included).
_ROLE_WORD = re.compile(
    r"(?i)(?:врач|доктор|терапевт|эндокринолог|педиатр|хирург|кардиолог|невролог|гинеколог|"
    r"провизор|фармацевт|тренер|менеджер|администратор|специалист|медсестра|"
    r"shifokor|vrach|endokrinolog|terapevt|farmatsevt|provizor|murabbiy|menejer|administrator|"
    r"mutaxassis|hamshira|шифокор|врач|ҳамшира|мураббий)")


def is_owner_title(title: str) -> bool:
    title = (title or "").strip()
    if not title or _SUBORDINATE.search(title) or _FORMER.search(title):
        return False
    return bool(_OWNER_TITLE.search(title))


def is_role_title(title: str) -> bool:
    """Reads as somebody's job ("Врач-эндокринолог", "Bosh shifokor")."""
    title = (title or "").strip()
    if not title or len(title) > 90 or len(title.split()) > 8:
        return False
    return bool(_OWNER_TITLE.search(title) or _HEAD_TITLE.search(title) or _ROLE_WORD.search(title))


def owner_rank(title: str) -> int | None:
    """How surely this is the decision maker, on people.owner_rank's scale,
    or None when the title says nothing in these languages."""
    t = (title or "").strip()
    if not t or not _CYRILLIC.search(t) and not re.search(
            r"(?i)shifokor|vrach|direktor|asoschi|sischi|muassis|egasi|rahbar|boshqaruvchi|mudir|"
            r"boshlig|o.?rinbosar|yordamchi", t):
        return None
    if is_owner_title(t):
        low = t.lower()
        if re.search(r"владел|совладел|учредител|основател|egasi|asoschi|muassis|sischi|эгаси|асосчи|муассис|таъсисчи", low):
            return 100
        if re.search(r"главн\w* врач|главврач|bosh shifokor|bosh vrach|бош шифокор|бош врач", low):
            return 97
        return 95
    if _SUBORDINATE.search(t) or _FORMER.search(t):
        return 20
    if _HEAD_TITLE.search(t):
        return 60
    if _ROLE_WORD.search(t):
        return 30
    return 10


# ── people on a page ─────────────────────────────────────────────────────

# "Главный врач: Иванова Мария Петровна", "Иванова М.П. — главный врач",
# "Direktor - Karimov Alisher".
_SEP = r"\s*(?:[:—–\-|,]|\s-\s)\s*"


def _lines(html: str) -> list[str]:
    text = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", html or "")
    text = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|h[1-6]|span|td|tr|dt|dd|strong|b|a|figcaption)>", "\n", text)
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", text))
    return [re.sub(r"\s+", " ", line).strip() for line in text.split("\n") if line.strip()]


def people_from_cis(html: str, url: str = "") -> list[dict]:
    """People a Russian or Uzbek page names with their job: a name and a
    title on neighbouring lines, or both on one line. Each comes back as
    people._person's dict; owner is set for the decision maker's titles."""
    from sellbird.collectors.people import _person

    lines = _lines(html)[:4000]
    found, seen = [], set()

    def add(name: tuple[str, str], title: str, raw: str):
        key = (name[0].lower(), name[1].lower())
        title = title.strip(" ,;:-–—|")
        if key in seen or not is_role_title(title):
            return
        seen.add(key)
        found.append(_person(name[0], name[1], title, source="card", full_name=raw.strip(),
                             evidence=f"{raw.strip()} — {title}", url=url,
                             owner=is_owner_title(title)))

    for i, line in enumerate(lines):
        if len(line) > 140:
            continue
        name = split_cis_name(line)
        if name:
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            prev = lines[i - 1] if i else ""
            if is_role_title(nxt):
                add(name, nxt, line)
            elif is_role_title(prev) and not split_cis_name(prev):
                add(name, prev, line)
            continue
        m = re.match(rf"^(?P<a>[^:—–|]{{3,70}}?){_SEP}(?P<b>.{{3,90}})$", line)
        if not m:
            continue
        a, b = m.group("a"), m.group("b")
        name_a, name_b = split_cis_name(a), split_cis_name(b)
        if name_b and is_role_title(a):
            add(name_b, a, b)
        elif name_a and is_role_title(b):
            add(name_a, b, a)
    return found


# Menu links that lead to where a CIS site names its people.
LINK_TEAM = (r"komanda|o-nas|o-klinike|o-kompanii|o-tsentre|vrachi|nashi-vrachi|specialisty|"
             r"spetsialisty|rukovodstvo|personal|sotrudniki|doctors?|team|"
             r"biz-haqimizda|haqimizda|shifokorlar|mutaxassislar|rahbariyat|jamoa|xodimlar|"
             r"команда|о-нас|о нас|о-клинике|о клинике|о компании|врачи|наши врачи|специалисты|"
             r"руководство|сотрудники|персонал|биз ҳақимизда|шифокорлар|мутахассислар|раҳбарият|жамоа")
LINK_CONTACT = r"kontakty|kontaktlar|aloqa|контакты|алоқа|bog'lanish|boglanish"


# ── opt-outs ─────────────────────────────────────────────────────────────

# A reply that asks to stop, in Russian and Uzbek. Each pattern needs the
# verb aimed at the sender, so "не пишите в WhatsApp, позвоните" and
# "отпишите нам счёт" (send us an invoice) aren't read as a stop.
_OPT_OUT_PATTERNS = (
    r"(?:больше\s+)?не\s+(?:пишите|пиши|присылайте|присылай|отправляйте|беспокойте|звоните)"
    r"(?:\s+(?:мне|нам))?(?:\s+больше)?(?=\s*(?:[.!;,]|$|\s+(?:пожалуйста|спасибо|никогда)))",
    r"(?:удалите|уберите|исключите|вычеркните)\s+(?:меня|нас|мой\s+(?:адрес|email|e-mail|номер|контакт)|"
    r"наш\s+(?:адрес|email|e-mail|номер|контакт))(?:\s+из\s+\w+(?:\s+\w+)?)?(?=\s*(?:[.!;,]|$|\s+пожалуйста))",
    r"отпишите\s+(?:меня|нас)(?:\s+от\s+\w+)?|отписаться(?=\s*(?:[.!;]|$))|"
    r"хочу\s+отписаться|прошу\s+(?:больше\s+)?не\s+(?:писать|беспокоить|присылать)",
    r"(?:нам\s+|мне\s+)?(?:это\s+)?не\s+интересно(?=\s*(?:[.!;,]|$|\s+спасибо))|"
    r"не\s+интересует(?=\s*(?:[.!;,]|$|\s+спасибо))",
    r"прекратите\s+(?:писать|присылать|рассылку|спам)|хватит\s+(?:писать|присылать|спамить)",
    # Uzbek Latin (apostrophes folded to "'" before matching).
    r"(?:boshqa|endi)\s+(?:menga\s+|bizga\s+)?(?:yozmang|yozmanglar|yubormang|yubormanglar|"
    r"bezovta\s+qilmang|qo'ng'iroq\s+qilmang)",
    r"(?:menga|bizga)\s+(?:boshqa\s+)?(?:yozmang|yubormang)|"
    r"ro'yxatdan\s+(?:o'chiring|chiqaring)|(?:meni|bizni)\s+(?:o'chiring|olib\s+tashlang|chiqaring)|"
    r"(?:menga|bizga)\s+qiziq\s+emas|qiziqmaymiz|qiziqmayman|kerak\s+emas(?=\s*(?:[.!;,]|$|\s+rahmat))",
    # Uzbek Cyrillic.
    r"(?:бошқа|энди)\s+(?:менга\s+|бизга\s+)?(?:езманг|езманглар|юборманг|безовта\s+қилманг)|"
    r"(?:мени|бизни)\s+(?:ўчиринг|олиб\s+ташланг|чиқаринг)|(?:менга|бизга)\s+қизиқ\s+эмас|"
    r"қизиқмаймиз|қизиқмайман|керак\s+эмас(?=\s*(?:[.!;,]|$|\s+раҳмат))",
)
_OPT_OUT_RE = re.compile(r"(?<!\w)(?:" + "|".join(_OPT_OUT_PATTERNS) + r")", re.I | re.M)
# Said alone, these mean stop.
# Compared after _fold, so "ё" is written "е" here.
BARE_OPT_OUTS = {"стоп", "отписаться", "отписка", "отпишите", "нет спасибо", "нет, спасибо",
                 "не интересно", "не интересует", "удалите", "to'xtating", "toxtating",
                 "kerak emas", "yo'q rahmat", "yoq rahmat", "тўхтатинг", "керак эмас",
                 "йўқ раҳмат", "йўқ, раҳмат"}
# "Не пишите на почту, лучше в Telegram" is a preference, not a stop.
_NOT_A_STOP_AFTER = re.compile(
    r"(?i)^[^.!?\n]{0,40}(?:лучше|а\s+в|звоните|позвоните|в\s+телеграм|в\s+telegram|в\s+whatsapp|"
    r"до\s+(?:понедельник|вторник|сред|четверг|пятниц|суббот|воскресен|конца|января|февраля|марта|"
    r"апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)|yaxshisi|telegramga|qo'ng'iroq\s+qiling)")


def _fold(text: str) -> str:
    out = (text or "").lower()
    for ch in _UZ_APOSTROPHE:
        out = out.replace(ch, "'")
    return out.replace("ё", "е")


def opt_out(text: str) -> str | None:
    """The words in a Russian or Uzbek reply that ask to stop, or None."""
    folded = _fold(text)
    for m in _OPT_OUT_RE.finditer(folded):
        if _NOT_A_STOP_AFTER.search(folded[m.end():]):
            continue
        return m.group(0).strip()
    bare = re.sub(r"[^\w\s',]", "", folded).strip(" ,")
    if bare in BARE_OPT_OUTS or bare.replace(",", "") in BARE_OPT_OUTS:
        return bare
    return None


# ── writing ──────────────────────────────────────────────────────────────

_RULES = {
    "ru": ("Write the whole email (subject and body) in Russian. Use the polite «Вы» form "
           "and address the person by first name and patronymic when both are known "
           "(«Мария Петровна»), otherwise «Здравствуйте». Plain business Russian, no "
           "anglicisms where a Russian word exists, no exclamation marks."),
    "uz": ("Write the whole email (subject and body) in Uzbek, Latin script (O'zbek lotin "
           "yozuvi), with the apostrophes o' and g'. Use the polite «Siz» form and greet with "
           "«Assalomu alaykum» and the person's name with «aka»/«opa» only if the facts make it "
           "natural; otherwise «Hurmatli» and the name. No exclamation marks."),
    "uz-cyrl": ("Write the whole email (subject and body) in Uzbek, Cyrillic script (ўзбек "
                "кирилл ёзуви), using ў, қ, ғ, ҳ. Use the polite «Сиз» form and greet with "
                "«Ассалому алайкум» or «Ҳурматли» and the person's name. No exclamation marks."),
}


def writer_language_rule(lang: str) -> str:
    """The prompt section that makes the Writer write in ``lang`` ("" for English)."""
    rule = _RULES.get(lang or "")
    if not rule:
        return ""
    return ("\n\nLANGUAGE: " + rule + "\nMerge variables such as {{first_name}} stay exactly as "
            "written. The rules above about length, one question and no pitch still apply; "
            "count words in this language.")


def resolve_language(setting: str, site_lang: str) -> str:
    """writer.language ("auto", "ru", "uz", "uz-cyrl", "en") and the site's
    detected language -> the language to write in."""
    setting = (setting or "auto").strip().lower()
    if setting in LANGUAGES:
        return setting
    return site_lang if site_lang in LANGUAGES else "en"


SITE_LANGUAGE_KEY = "site_language:"


async def site_language(state, domain: str) -> str:
    """The language Scout recorded for a company's website, or ""."""
    domain = (domain or "").strip().lower().removeprefix("www.")
    if not domain or state is None:
        return ""
    try:
        return await state.get_setting(SITE_LANGUAGE_KEY + domain, "")
    except Exception:
        return ""


async def remember_site_language(state, domain: str, html: str) -> str:
    domain = (domain or "").strip().lower().removeprefix("www.")
    lang = detect_language(html)
    if domain and state is not None:
        try:
            await state.set_setting(SITE_LANGUAGE_KEY + domain, lang)
        except Exception:
            pass
    return lang
