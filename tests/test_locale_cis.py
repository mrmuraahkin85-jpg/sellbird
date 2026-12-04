"""Russian and Uzbek: names, titles, language, opt-outs, addresses.

All people and businesses here are invented; domains are reserved (.example).
"""

import asyncio

import pytest

from sellbird import locale_cis as cis
from sellbird.collectors import people
from sellbird.config import SellbirdConfig, compliance_footer_lines
from sellbird.integrations.email_finder import build_email


@pytest.mark.parametrize("text,expected", [
    ("Иванова Мария Петровна", ("Мария", "Иванова")),
    ("Мария Петровна Иванова", ("Мария", "Иванова")),
    ("ИВАНОВ ИВАН", ("Иван", "Иванов")),
    ("Петров А. А.", ("А", "Петров")),
    ("А.А. Петров", ("А", "Петров")),
    ("Karimov Alisher Bahodirovich", ("Alisher", "Karimov")),
    ("Karimova Dilnoza Akmal qizi", ("Dilnoza", "Karimova")),
    ("Тошматов Ўткир", ("Ўткир", "Тошматов")),
    ("Д-р Сидорова Анна Викторовна", ("Анна", "Сидорова")),
])
def test_cis_names_in_either_order(text, expected):
    assert cis.split_cis_name(text) == expected


@pytest.mark.parametrize("text", ["Наши врачи", "Главный врач", "О клинике", "Biz haqimizda",
                                  "Медицинский центр", "Klinika markazi", "Ivan", "Петрович"])
def test_headings_and_titles_are_not_names(text):
    assert cis.split_cis_name(text) is None


def test_english_names_are_left_to_the_english_parser():
    assert cis.split_cis_name("John Smith") is None
    assert people.split_person_name("John Smith") == ("John", "Smith")


@pytest.mark.parametrize("title,owner", [
    ("Главный врач", True), ("Генеральный директор", True), ("Учредитель", True),
    ("Bosh shifokor", True), ("Asoschisi", True), ("Бош шифокор", True), ("Direktor", True),
    ("Заместитель главного врача", False), ("Врач-эндокринолог", False),
    ("Заведующая отделением", False), ("Bosh shifokor o'rinbosari", False),
    ("Бывший директор", False),
])
def test_decision_maker_titles(title, owner):
    assert cis.is_owner_title(title) is owner
    assert people.is_owner_title(title) is owner


def test_the_chief_physician_outranks_a_department_head_who_outranks_a_doctor():
    assert people.owner_rank("Главный врач") > people.owner_rank("Заведующая отделением") \
        > people.owner_rank("Врач-эндокринолог")
    assert people.owner_rank("Учредитель") >= people.owner_rank("Главный врач")


def test_people_on_a_russian_and_uzbek_team_page():
    html = """<html lang="en"><body><h2>Руководство</h2>
      <div class="card"><div>Иванова Мария Петровна</div><div>Главный врач</div></div>
      <p>Заведующая отделением эндокринологии: Сидорова Анна Викторовна</p>
      <p>Bosh shifokor — Karimov Alisher</p>
      <p>Наши врачи</p><p>Медицинский центр</p></body></html>"""
    found = people.find_people([("https://clinic.example/o-nas", html)], "clinic.example", "Clinic")
    names = [(p["first_name"], p["last_name"], p["owner"]) for p in found]
    assert ("Мария", "Иванова", True) in names
    assert ("Alisher", "Karimov", True) in names
    assert ("Анна", "Сидорова", False) in names
    assert found[0]["owner"] and found[-1]["last_name"] == "Сидорова"


def test_team_links_in_russian_and_uzbek_menus_are_followed():
    html = ('<a href="/o-nas/">О нас</a><a href="/shifokorlar">Shifokorlar</a>'
            '<a href="/news/1">Новости</a><a href="/kontakty">Контакты</a>')
    links = people.menu_links(html, "https://clinic.example/")
    assert "https://clinic.example/o-nas/" in links and "https://clinic.example/shifokorlar" in links
    assert links.index("https://clinic.example/kontakty") == len(links) - 1


@pytest.mark.parametrize("html,lang", [
    ('<html lang="en"><p>Добро пожаловать в нашу клинику. Запись к врачу по телефону.</p></html>', "ru"),
    ('<html lang="ru"><p>Bizning klinikamiz haqida batafsil. Qabul va shifokorlar xizmatlari '
     'uchun bog\'laning, biz yordam beramiz.</p></html>', "uz"),
    ('<p>Бизнинг клиникамизда малакали шифокорлар қабул қилади ва ҳамма учун хизмат кўрсатади.</p>',
     "uz-cyrl"),
    ('<html lang="uz"><p>Clinic</p></html>', "uz"),
    ("<p>Online booking for dental clinics.</p>", "en"),
])
def test_site_language(html, lang):
    assert cis.detect_language(html) == lang


def test_cyrillic_names_become_latin_addresses():
    assert build_email("{f}.{l}", "Ўткир", "Тошматов", "clinic.example") == "otkir.toshmatov@clinic.example"
    assert build_email("{fi}{l}", "Мария", "Хасанова", "clinic.example") == "mxasanova@clinic.example"
    assert build_email("{f}.{l}", "Oʻtkir", "Gʻulomov", "clinic.example") == "otkir.gulomov@clinic.example"


@pytest.mark.parametrize("text,stop", [
    ("Не пишите мне больше.", True),
    ("Отпишите меня, пожалуйста", True),
    ("Нам это не интересно, спасибо", True),
    ("стоп", True),
    ("Boshqa yozmang", True),
    ("Menga qiziq emas", True),
    ("Бошқа ёзманг", True),
    ("Не пишите на почту, лучше в телеграм", False),
    ("Интересно, пришлите прайс", False),
    ("Qiziq, narxini yuboring", False),
])
def test_russian_and_uzbek_opt_outs(text, stop):
    assert bool(cis.opt_out(text)) is stop


def test_the_reply_handler_honours_a_russian_opt_out():
    from sellbird.agents import handler
    reason = handler._opt_out_reason("Не пишите мне больше.", "Не пишите мне больше.")
    assert reason and reason["rule"] == "phrase"
    assert handler._opt_out_reason("Да, интересно. Когда удобно?", "Да, интересно. Когда удобно?") is None


def test_writer_language_rule_and_setting():
    assert cis.writer_language_rule("en") == ""
    assert "Russian" in cis.writer_language_rule("ru")
    assert "Latin script" in cis.writer_language_rule("uz")
    assert cis.resolve_language("auto", "ru") == "ru"
    assert cis.resolve_language("uz", "ru") == "uz"
    assert cis.resolve_language("auto", "") == "en"


def _config(**extra):
    base = {"persona": {"name": "Test Sender", "company": "Example Co", "role": "Sales",
                        "email": "sender@example.com", "tone": "plain", "linkedin": ""},
            "product": {"name": "Widget", "description": "A widget", "pricing": "",
                        "key_benefits": [], "objection_responses": {}},
            "icp": {"industries": [], "company_size": "", "titles": [], "geography": []}}
    base.update(extra)
    return SellbirdConfig(**base)


def test_the_opt_out_line_follows_the_email_language():
    config = _config(compliance={"opt_out_line": "Reply no thanks to stop.",
                                 "opt_out_lines": {"ru": "Ответьте «нет», и я больше не напишу."}})
    assert compliance_footer_lines(config, "ru")[-1].startswith("Ответьте")
    assert compliance_footer_lines(config, "uz")[-1] == "Reply no thanks to stop."
    assert compliance_footer_lines(config)[-1] == "Reply no thanks to stop."


def test_writer_language_setting_is_checked():
    with pytest.raises(Exception):
        _config(writer={"language": "klingon"})
    assert _config(writer={"language": "uz-cyrl"}).writer.language == "uz-cyrl"


def test_scout_remembers_the_site_language(tmp_path):
    from sellbird.state import StateManager
    state = StateManager(str(tmp_path / "s.db"))
    asyncio.run(state.init_db())
    lang = asyncio.run(cis.remember_site_language(state, "www.Clinic.example",
                                                  "<p>Добро пожаловать в клинику</p>"))
    assert lang == "ru"
    assert asyncio.run(cis.site_language(state, "clinic.example")) == "ru"
