import asyncio
import importlib.util
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import torch

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / 'vexar_news_bot.py'

spec = importlib.util.spec_from_file_location('vexar_news_bot', MODULE_PATH)
appmod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(appmod)


class DictInputs(dict):
    def to(self, device):
        return self


class FakeSeqModel:
    def __init__(self, answer):
        self.answer = answer
        self.device = torch.device('cpu')
    def eval(self):
        return self
    def generate(self, **kwargs):
        return torch.tensor([[1, 2]])


class FakeTokenizer:
    def __init__(self, decoded='عنوان فارسی\nمتن فارسی درباره خبر.'):
        self.decoded = decoded
        self.eos_token_id = 0
    def __call__(self, text, **kwargs):
        return DictInputs({'input_ids': torch.tensor([[1, 2]]), 'attention_mask': torch.tensor([[1, 1]])})
    def decode(self, ids, **kwargs):
        return self.decoded
    def apply_chat_template(self, *args, **kwargs):
        return DictInputs({'input_ids': torch.tensor([[1, 2]]), 'attention_mask': torch.tensor([[1, 1]])})


class FakeCausalModel:
    def __init__(self):
        self.device = torch.device('cpu')
    def eval(self):
        return self
    def generate(self, **kwargs):
        return torch.tensor([[1, 2, 3, 4]])


class FakeCausalTokenizer(FakeTokenizer):
    def __init__(self):
        super().__init__('ignored')
    def decode(self, ids, **kwargs):
        return 'TITLE: نسخه فارسی خبر\nBODY: این متن فارسی برای آزمون بازنویسی آماده شده است.'


class FakeBot:
    def __init__(self):
        self.calls = []
        self.counter = 0
    async def send_message(self, **kwargs):
        self.counter += 1
        self.calls.append(('send_message', kwargs))
        return SimpleNamespace(message_id=self.counter)
    async def send_photo(self, **kwargs):
        self.counter += 1
        self.calls.append(('send_photo', kwargs))
        return SimpleNamespace(message_id=self.counter)


class FakeStatus:
    def __init__(self):
        self.edits = []
    async def edit_text(self, text):
        self.edits.append(text)


class FakeMessage:
    def __init__(self):
        self.sent = []
    async def reply_text(self, text):
        self.sent.append(text)
        self.last_status = FakeStatus()
        return self.last_status


class FakeChat:
    type = 'private'


class FakeUpdate:
    effective_chat = FakeChat()
    def __init__(self):
        self.message = FakeMessage()


class FakeApplication:
    def __init__(self, bot):
        self.bot = bot
        self.vexar_auto_task = None



def reset_db(path):
    appmod.DB_PATH = Path(path)
    if appmod.DB_PATH.exists():
        appmod.DB_PATH.unlink()
    appmod.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    appmod.runtime_stats.clear()
    appmod.init_db()


def make_entry(i='1', title='Test News', url='https://example.com/article/1', summary=None):
    return SimpleNamespace(
        id=i,
        guid=i,
        link=url,
        title=title,
        summary=summary or 'The company announced a new technology product for gamers and creators.',
        published_parsed=(2026, 9, 18, 12, 0, 0, 4, 261, 0),
        media_content=[{'url': 'https://example.com/rss-image.jpg', 'type': 'image/jpeg'}],
    )


def install_fake_feed(entries):
    class FakeFeedParser:
        def parse(self, url):
            return SimpleNamespace(entries=list(entries))
    appmod.feedparser = FakeFeedParser()


def setup_fake_models():
    appmod.mt5_model = FakeSeqModel('x')
    appmod.mt5_tokenizer = FakeTokenizer('این ترجمه فارسی خبر است و با اصطلاحات درست نوشته شده.')
    appmod.opus_model = FakeSeqModel('x')
    appmod.opus_tokenizer = FakeTokenizer('ترجمه جایگزین فارسی خبر برای آزمون.')
    appmod.local_llm_model = FakeCausalModel()
    appmod.local_llm_tokenizer = FakeCausalTokenizer()
    appmod.local_llm_name = 'Qwen2.5-1.5B-Instruct (test adapter)'


def clear_models():
    appmod.mt5_model = None
    appmod.mt5_tokenizer = None
    appmod.opus_model = None
    appmod.opus_tokenizer = None
    appmod.local_llm_model = None
    appmod.local_llm_tokenizer = None
    appmod.local_llm_name = ''


def test_sqlite_and_duplicate():
    reset_db(ROOT / 'evidence' / 'test_dup.db')
    appmod.mark_sent('id-1', 'GameSpot', 'A title', 'https://example.com/a', '2026-09-18T12:00:00+00:00')
    assert appmod.already_sent('id-1', 'https://different.example/a')
    assert appmod.already_sent('id-2', 'https://example.com/a')
    assert not appmod.already_sent('id-2', 'https://example.com/b')
    with sqlite3.connect(appmod.DB_PATH) as conn:
        row = conn.execute('SELECT source, entry_id, title, url, fetched_at, published_at FROM articles').fetchone()
        count = conn.execute('SELECT COUNT(*) FROM articles').fetchone()[0]
    assert count == 1
    assert row[0:4] == ('GameSpot', 'id-1', 'A title', 'https://example.com/a')


def test_rss_text_image_and_fallback():
    entry = make_entry()
    install_fake_feed([entry])
    rows = appmod.fetch_rss_entries(['GameSpot'])
    assert len(rows) == 1
    source, parsed = rows[0]
    assert source == 'GameSpot'
    html = '<html><head><meta property="og:image" content="/main.jpg"></head><body><article><p>This is the first article paragraph with enough content.</p><p>This is the second article paragraph with enough content.</p></article></body></html>'
    extracted = appmod.extract_text_from_html(html)
    image = appmod.extract_image_from_html(html, entry.link)
    assert 'first article paragraph' in extracted
    assert image == 'https://example.com/main.jpg'
    rss_image = appmod.extract_image_from_entry(entry, entry.link)
    assert rss_image == 'https://example.com/rss-image.jpg'


def test_translation_and_llm_adapters():
    setup_fake_models()
    appmod.runtime_stats.clear()
    fa = appmod.translate_to_fa('This is an English technology news sentence.')
    assert appmod.has_persian_text(fa, 15)
    title, body, tags = appmod.improve_with_llm('English title', 'English body', fa, fa, 'gaming')
    assert appmod.has_persian_text(title, 8)
    assert appmod.has_persian_text(body, 30)
    assert tags
    assert appmod.normalize_fa_terms('طراح خلاق در پروژه') == 'کارگردان خلاق در پروژه'


def run_pipeline(page_mode='ok'):
    reset_db(ROOT / 'evidence' / f'pipeline_{page_mode}.db')
    appmod.CATEGORIES['test'] = ['GameSpot']
    setup_fake_models()
    entry = make_entry('entry-100', 'Amazing New Game Technology', 'https://example.com/news/100')
    install_fake_feed([entry])
    if page_mode == 'ok':
        html = '<html><head><meta property="og:image" content="/article.jpg"></head><body><article><p>The studio announced a new game technology that improves loading times and visual quality for modern players.</p><p>The team says the feature will be tested in an upcoming update later this year.</p></article></body></html>'
        appmod.fetch_article_page = lambda url: html
    elif page_mode == '403':
        def fail(url):
            raise appmod.requests.HTTPError('403 Client Error: Forbidden')
        appmod.fetch_article_page = fail
    else:
        raise ValueError(page_mode)
    bot = FakeBot()
    context = SimpleNamespace(bot=bot)
    status = FakeStatus()
    result = asyncio.run(appmod.process_latest_article(context, 'test', status))
    return result, bot, status, entry


def test_pipeline_page_success_and_publish():
    appmod.ALLOW_REPOST = False
    result, bot, status, entry = run_pipeline('ok')
    assert result['success'] is True
    assert result['image'] is True
    assert len(bot.calls) >= 1
    assert appmod.count_sent_articles() == 1
    assert appmod.runtime_stats['text_extractable'] == 1
    assert appmod.runtime_stats['translated'] == 1
    assert appmod.runtime_stats['rewritten'] == 1
    assert appmod.runtime_stats['published'] == 1
    assert any('انتشار' in x or 'موفق' in x for x in status.edits)

    # Same entry again: duplicate must stop publication.
    second_status = FakeStatus()
    second_bot = FakeBot()
    second = asyncio.run(appmod.process_latest_article(SimpleNamespace(bot=second_bot), 'test', second_status))
    assert second['success'] is False
    assert second['reason'] == 'no_article'
    assert len(second_bot.calls) == 0
    assert appmod.runtime_stats['duplicates'] >= 1


def test_pipeline_403_fallback():
    appmod.ALLOW_REPOST = False
    result, bot, status, entry = run_pipeline('403')
    assert result['success'] is True
    assert appmod.runtime_stats['page_failed'] == 1
    assert appmod.runtime_stats['published'] == 1
    assert len(bot.calls) >= 1


def test_command_handlers_and_auto_status():
    appmod.ALLOW_REPOST = False
    reset_db(ROOT / 'evidence' / 'commands.db')
    appmod.runtime_stats.clear()
    bot = FakeBot()
    application = FakeApplication(bot)

    async def scenario():
        async def quick_process(context, category, status_message=None):
            return {'success': True, 'source': 'GameSpot', 'category': category, 'repost': False}

        original = appmod.process_latest_article
        appmod.process_latest_article = quick_process
        try:
            update = FakeUpdate()
            ctx = SimpleNamespace(args=[], application=application, bot=bot)
            await appmod.start_cmd(update, ctx)
            assert 'منتشر شد' in update.message.last_status.edits[-1]

            update2 = FakeUpdate()
            ctx2 = SimpleNamespace(args=['gaming'], application=application, bot=bot)
            await appmod.news_cmd(update2, ctx2)
            assert 'منتشر شد' in update2.message.last_status.edits[-1]

            status_update = FakeUpdate()
            ctx3 = SimpleNamespace(args=[], application=application, bot=bot)
            await appmod.status_cmd(status_update, ctx3)
            assert status_update.message.sent

            auto_update = FakeUpdate()
            await appmod.auto_cmd(auto_update, SimpleNamespace(application=application, args=[]))
            assert application.vexar_auto_task is not None
            await asyncio.sleep(0)
            assert not application.vexar_auto_task.done()

            await appmod.auto_cmd(FakeUpdate(), SimpleNamespace(application=application, args=[]))
            assert application.vexar_auto_task is None
        finally:
            appmod.process_latest_article = original

    asyncio.run(scenario())


if __name__ == '__main__':
    import pytest
    raise SystemExit(pytest.main([__file__, '-q']))
