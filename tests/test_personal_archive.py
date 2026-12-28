from datetime import timedelta
from unittest.mock import patch

import pytest
from django.test import Client
from django.utils import timezone

from blog.models import Category, Comment, Post, User

pytestmark = pytest.mark.django_db


@pytest.fixture
def entry():
    return Post.objects.create(
        author=User.objects.create_user(username='writer'),
        category=Category.objects.create(title='Учёба', slug='study'),
        title='Практикум в декабре', text='Запись о занятии',
        pub_date=timezone.now() - timedelta(hours=1),
    )


@pytest.fixture
def writer(entry):
    client = Client()
    client.force_login(entry.author)
    return client


@pytest.fixture
def reader():
    client = Client()
    client.force_login(User.objects.create_user(username='reader'))
    return client


def test_archive_roundtrip(writer, reader, entry):
    url = f'/posts/{entry.pk}/'
    assert 'Скрыть в архив' in writer.get(url).content.decode()
    assert reader.post(url + 'comment/', {'text': 'Спасибо'}).status_code == 302
    assert writer.post(url + 'archive/').url == '/archive/'
    assert entry.title in writer.get('/archive/').content.decode()
    assert entry.title not in reader.get('/archive/').content.decode()
    assert writer.get(url).status_code == 200
    assert reader.get(url).status_code == 404
    assert Client().get(url).status_code == 404
    assert reader.post(url + 'comment/', {'text': 'Ещё'}).status_code == 404
    for page in ['/', '/category/study/', '/profile/writer/']:
        assert entry.title not in reader.get(page).content.decode()
        assert entry.title not in writer.get(page).content.decode()
    assert writer.post(url + 'restore/').url == url
    assert 'Спасибо' in reader.get(url).content.decode()
    assert entry.title in reader.get('/').content.decode()
    assert entry.comments.count() == 1


@pytest.mark.parametrize('restriction', ['admin', 'category', 'scheduled'])
def test_restore_respects_restrictions(writer, reader, entry, restriction):
    url = f'/posts/{entry.pk}/'
    writer.post(url + 'archive/')
    if restriction == 'admin':
        Post.objects.filter(pk=entry.pk).update(is_published=False)
    elif restriction == 'category':
        entry.category.is_published = False
        entry.category.save()
    else:
        Post.objects.filter(pk=entry.pk).update(
            pub_date=timezone.now() + timedelta(days=1)
        )
    writer.post(url + 'restore/')
    assert reader.get(url).status_code == 404
    assert entry.title in writer.get('/profile/writer/').content.decode()
    assert entry.title not in reader.get('/profile/writer/').content.decode()


def test_only_owner_can_modify(writer, reader, entry):
    url = f'/posts/{entry.pk}/'
    assert reader.post(url + 'edit/', {'title': 'Другой'}).url == url
    assert reader.post(url + 'delete/').status_code == 404
    assert reader.post(url + 'archive/').status_code == 404
    writer.post(url + 'archive/')
    assert reader.post(url + 'restore/').status_code == 404
    entry.refresh_from_db()
    assert entry.is_archived and entry.title == 'Практикум в декабре'


def test_comment_owner(entry, reader):
    comment = Comment.objects.create(
        post=entry, author=entry.author, text='Исходный'
    )
    for action in ['edit', 'delete']:
        url = f'/posts/{entry.pk}/{action}_comment/{comment.pk}/'
        assert reader.post(url, {'text': 'Подмена'}).status_code == 404
    comment.refresh_from_db()
    assert comment.text == 'Исходный'


def test_archive_access(entry, writer):
    url = f'/posts/{entry.pk}/archive/'
    assert Client().get('/archive/').url.startswith('/auth/login/')
    assert writer.get(url).status_code == 405
    client = Client(enforce_csrf_checks=True)
    client.force_login(entry.author)
    response = client.post(url)
    assert response.status_code == 403
    assert 'pages/403csrf.html' in [t.name for t in response.templates]
    entry.refresh_from_db()
    assert not entry.is_archived


def test_error_pages(settings):
    settings.DEBUG = False
    client = Client(raise_request_exception=False)
    missing = client.get('/missing-page/')
    assert missing.status_code == 404
    assert 'pages/404.html' in [t.name for t in missing.templates]
    with patch('blog.views.post_page', side_effect=RuntimeError):
        error = client.get('/')
    assert error.status_code == 500
    assert 'pages/500.html' in [t.name for t in error.templates]


def test_archive_deletion(writer, entry):
    url = f'/posts/{entry.pk}/'
    writer.post(url + 'archive/')
    assert writer.get(url + 'delete/').status_code == 200
    assert Post.objects.filter(pk=entry.pk).exists()
    assert writer.post(url + 'delete/').status_code == 302
    assert not Post.objects.filter(pk=entry.pk).exists()


def test_archive_pagination(writer, reader, entry):
    for number in range(11):
        Post.objects.create(
            author=entry.author, category=entry.category, title=str(number),
            text='Архив', pub_date=entry.pub_date, is_archived=True,
        )
    assert len(writer.get('/archive/').context['page_obj']) == 10
    assert len(writer.get('/archive/?page=2').context['page_obj']) == 1
    assert len(reader.get('/archive/').context['page_obj']) == 0
