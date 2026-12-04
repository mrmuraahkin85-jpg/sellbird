"""The Telegram bot: pairing, Start links from emails, relaying, opt-outs,
approvals and messages you send yourself. A fake bot stands in for
Telegram; every person and business is invented."""

import asyncio
import sqlite3

import pytest

from sellbird import telegram_channel as tc
from sellbird.config import SellbirdConfig

OWNER = 1001
CONTACT = 2002


def run(coro):
    return asyncio.run(coro)


class FakeBot:
    def __init__(self):
        self.sent, self.edits, self.answers = [], [], []
        self._mid = 100

    async def get_me(self):
        return {"username": "d1_test_bot"}

    async def get_updates(self, offset=0, timeout=25):
        return []

    async def send_message(self, chat_id, text, *, buttons=None, reply_to=None):
        self._mid += 1
        self.sent.append({"chat_id": chat_id, "text": text, "buttons": buttons, "mid": self._mid})
        return {"message_id": self._mid}

    async def edit_buttons(self, chat_id, message_id, buttons=None):
        self.edits.append((chat_id, message_id, buttons))

    async def answer_callback(self, callback_id, text=""):
        self.answers.append(text)

    def to(self, chat_id):
        return [m for m in self.sent if m["chat_id"] == chat_id]


class FakeBrain:
    last_reply_empty = False

    def __init__(self, body="Здравствуйте. Меня зовут Тест, компания Example. Можно рассказать о сенсоре?"):
        self.body, self.prompts = body, []

    async def think_json(self, prompt, **kw):
        self.prompts.append(prompt)
        return {"body": self.body}


def _config(**telegram):
    return SellbirdConfig(
        persona={"name": "Test Sender", "company": "Example Co", "role": "Sales",
                 "email": "sender@example.com", "tone": "plain", "linkedin": ""},
        product={"name": "Widget", "description": "A widget", "pricing": "", "key_benefits": ["Saves time"],
                 "objection_responses": {}},
        icp={"industries": [], "company_size": "", "titles": [], "geography": []},
        telegram={"enabled": True, "owner_chat_ids": [OWNER], **telegram})


@pytest.fixture
def state(tmp_path):
    from sellbird.state import StateManager
    sm = StateManager(str(tmp_path / "sellbird.db"))
    run(sm.init_db())
    with sqlite3.connect(sm.db_path) as conn:
        conn.execute("INSERT INTO companies (id, name, domain, phone) VALUES "
                     "('c1', 'Clinic One', 'clinic.example', '+998 90 000-00-01')")
        conn.execute("INSERT INTO prospects (id, company_id, first_name, last_name, title, company, email, status) "
                     "VALUES ('p1', 'c1', 'Мария', 'Иванова', 'Главный врач', 'Clinic One', "
                     "'m.ivanova@clinic.example', 'contacted')")
        conn.execute("INSERT INTO outbox (id, prospect_id, step, kind, to_email, subject, body, status) "
                     "VALUES ('o2', 'p1', 2, 'sequence', 'm.ivanova@clinic.example', 'Re', 'Follow up', "
                     "'pending_review')")
    run(sm.set_setting("site_language:clinic.example", "ru"))
    return sm


def _channel(state, **telegram):
    bot = FakeBot()
    return tc.TelegramChannel(state, _config(**telegram), env=None, bot=bot, brain=FakeBrain()), bot


def _msg(chat_id, text, **extra):
    return {"message": {"message_id": 7, "chat": {"id": chat_id, "type": "private"},
                        "from": {"id": chat_id, "first_name": "Anon", "language_code": "ru"},
                        "text": text, **extra}}


def test_start_codes_are_signed_and_cannot_be_guessed():
    code = tc.link_code("abc123", "secret")
    assert tc.prospect_from_code(code, "secret") == "abc123"
    assert tc.prospect_from_code(code, "other") == ""
    assert tc.prospect_from_code(code.replace("abc123", "abc124"), "secret") == ""
    assert len(code) <= 64 and code.replace("_", "").isalnum()


def test_uzbek_phone_numbers():
    assert tc.normalise_phone("+998 90 123-45-67") == "+998901234567"
    assert tc.normalise_phone("998901234567") == "+998901234567"
    assert tc.normalise_phone("90 123 45 67") == "+998901234567"
    assert tc.normalise_phone("8 90 123 45 67") == "+998901234567"
    assert tc.normalise_phone("") == ""


def test_pairing_makes_a_chat_the_control_panel(state):
    channel, bot = _channel(state, owner_chat_ids=[])
    code = run(tc.new_pair_code(state))
    run(channel.handle_update(_msg(555, f"/start pair-{code}")))
    assert 555 in run(tc.owner_ids(state, channel.config))
    run(channel.handle_update(_msg(556, f"/start pair-{code}")))      # used once only
    assert 556 not in run(tc.owner_ids(state, channel.config))


def test_start_from_an_email_link_stops_the_sequence_and_tells_you(state):
    channel, bot = _channel(state)
    secret = run(tc.link_secret(state))
    run(channel.handle_update(_msg(CONTACT, f"/start {tc.link_code('p1', secret)}")))
    chat = run(channel.store.chat(CONTACT))
    assert chat["prospect_id"] == "p1" and chat["language"] == "ru"
    assert bot.to(CONTACT)[0]["text"].startswith("Здравствуйте")
    assert "pressed Start" in bot.to(OWNER)[-1]["text"]
    assert run(state.get_outbox_item("o2"))["status"] == "cancelled"
    assert run(state.get_prospect("p1")).status == "replied"


def test_messages_are_relayed_both_ways(state):
    channel, bot = _channel(state)
    secret = run(tc.link_secret(state))
    run(channel.handle_update(_msg(CONTACT, f"/start {tc.link_code('p1', secret)}")))
    run(channel.handle_update(_msg(CONTACT, "Сколько стоит сенсор?")))
    copy = bot.to(OWNER)[-1]
    assert "Сколько стоит сенсор?" in copy["text"] and "Иванова" in copy["text"]
    reply = _msg(OWNER, "Пришлю прайс сегодня.", reply_to_message={"message_id": copy["mid"]})
    run(channel.handle_update(reply))
    assert bot.to(CONTACT)[-1]["text"] == "Пришлю прайс сегодня."


def test_a_stop_on_telegram_is_an_opt_out(state):
    channel, bot = _channel(state)
    secret = run(tc.link_secret(state))
    run(channel.handle_update(_msg(CONTACT, f"/start {tc.link_code('p1', secret)}")))
    run(channel.handle_update(_msg(CONTACT, "Не пишите мне больше.")))
    assert run(state.get_prospect("p1")).status == "opted_out"
    assert run(state.is_suppressed("m.ivanova@clinic.example"))
    assert run(channel.store.chat(CONTACT))["status"] == "opted_out"
    before = len(bot.to(CONTACT))
    run(channel.handle_update(_msg(CONTACT, "ещё вопрос")))
    assert len(bot.to(CONTACT)) == before        # nothing more goes to them


def test_a_start_without_a_code_is_a_lead(state):
    channel, bot = _channel(state)
    run(channel.handle_update(_msg(CONTACT, "/start")))
    leads = run(state.get_leads())
    assert len(leads) == 1 and leads[0]["source"] == "text"
    assert "New Telegram contact" in bot.to(OWNER)[-1]["text"]


def test_strangers_cannot_press_your_buttons(state):
    channel, bot = _channel(state)
    run(channel.handle_update({"callback_query": {"id": "q", "data": "ap:o2",
                                                  "message": {"message_id": 1, "chat": {"id": 999}}}}))
    assert run(state.get_outbox_item("o2"))["status"] == "pending_review"


def test_you_approve_from_telegram(state):
    channel, bot = _channel(state)
    assert run(channel.notify_outbox()) == 1
    assert run(channel.notify_outbox()) == 0                 # told once
    run(channel.handle_update({"callback_query": {"id": "q", "data": "ap:o2",
                                                  "message": {"message_id": 1, "chat": {"id": OWNER}}}}))
    item = run(state.get_outbox_item("o2"))
    assert item["status"] == "approved" and item["approved_by"] == "you"


def test_messages_to_send_yourself_are_written_shown_and_tracked(state):
    with sqlite3.connect(state.db_path) as conn:
        conn.execute("UPDATE prospects SET status = 'new'")
    channel, bot = _channel(state, manual_drafts_per_day=5)
    assert run(channel.make_drafts()) == 1
    assert run(channel.make_drafts()) == 0                   # one per business
    assert "Russian" in channel.brain.prompts[0]
    draft = run(channel.store.drafts("pending"))[0]
    assert draft["phone"] == "+998900000001" and draft["language"] == "ru"
    assert run(channel.notify_drafts()) == 1
    shown = bot.to(OWNER)[-1]
    assert shown["buttons"][0][0]["url"] == "https://t.me/+998900000001"
    run(channel.handle_update({"callback_query": {"id": "q", "data": f"ts:{draft['id']}",
                                                  "message": {"message_id": shown["mid"], "chat": {"id": OWNER}}}}))
    assert run(channel.store.draft(draft["id"]))["status"] == "sent"
    assert run(state.get_prospect("p1")).status == "contacted"


def test_no_draft_for_a_business_on_the_do_not_contact_list(state):
    with sqlite3.connect(state.db_path) as conn:
        conn.execute("UPDATE prospects SET status = 'new'")
    channel, bot = _channel(state)
    channel.config.compliance.do_not_contact = ["clinic.example"]
    assert run(channel.make_drafts()) == 0


def test_the_email_line_carries_the_persons_link_in_their_language():
    config = _config()
    line = tc.email_link_line(config, "d1_test_bot", "p1", "secret", "Здравствуйте, Мария Петровна.")
    assert line.startswith("Удобнее в Telegram?") and "https://t.me/d1_test_bot?start=p" in line
    assert tc.email_link_line(_config(link_in_email=False), "d1_test_bot", "p1", "s", "Hi") == ""


def test_a_cold_email_leaves_with_its_link_and_a_russian_opt_out_line():
    from sellbird.agents.sender import Sender
    sender = Sender.__new__(Sender)
    sender.config = _config()
    sender.config.compliance.opt_out_lines = {"ru": "Ответьте «нет», и я больше не напишу."}
    sender._telegram = ("d1_test_bot", "secret")
    body = sender._outgoing_body({"kind": "sequence", "body": "Здравствуйте, Мария Петровна.",
                                  "prospect_id": "p1"})
    assert "https://t.me/d1_test_bot?start=" + tc.link_code("p1", "secret") in body
    assert body.rstrip().endswith("Ответьте «нет», и я больше не напишу.")
    assert sender._outgoing_body({"kind": "sequence", "body": body, "prospect_id": "p1"}) == body
    sender._telegram = None
    assert "t.me" not in sender._outgoing_body({"kind": "sequence", "body": "Hi there.", "prospect_id": "p1"})
