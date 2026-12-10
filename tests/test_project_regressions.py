"""Проверки маршрутов профиля и пограничных сценариев форм."""

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from blog.models import Category, Comment, Post

pytestmark = pytest.mark.django_db


@pytest.fixture
def regression_post(user):
    """Создать доступную публикацию для проверок форм."""
    category = Category.objects.create(
        title='Категория', slug='regression', description='Описание',
    )
    return Post.objects.create(
        title='Публикация', text='Текст', author=user,
        category=category, pub_date=timezone.now(),
    )


def test_profile_username_edit(client):
    """Логин edit не должен перекрываться формой редактирования."""
    owner = get_user_model().objects.create_user(username='edit')
    response = client.get(reverse('blog:profile', args=[owner.username]))
    assert response.status_code == 200
    assert response.context['profile'] == owner


@pytest.mark.parametrize('method', ['get', 'post'])
def test_guest_cannot_edit_post(client, regression_post, method):
    """Гость перенаправляется на вход, не изменяя пост."""
    edit_url = reverse('blog:edit_post', args=[regression_post.pk])
    response = getattr(client, method)(
        edit_url,
    )
    assert response.status_code == 302
    assert response.url == f'{reverse("login")}?next={edit_url}'
    regression_post.refresh_from_db()
    assert regression_post.title == 'Публикация'


def test_empty_forms_show_errors(user_client, user, regression_post):
    """Пустой POST показывает ошибки обязательных полей форм."""
    comment = Comment.objects.create(
        post=regression_post, author=user, text='Комментарий',
    )
    urls = [
        reverse('blog:create_post'),
        reverse('blog:edit_post', args=[regression_post.pk]),
        reverse('blog:edit_profile'),
        reverse('blog:add_comment', args=[regression_post.pk]),
        reverse('blog:edit_comment', args=[regression_post.pk, comment.pk]),
    ]
    for url in urls:
        response = user_client.post(url, {})
        assert response.status_code == 200
        assert response.context['form'].is_bound
        assert response.context['form'].errors


def test_comment_registered_in_admin():
    """Комментарии доступны для управления в админке."""
    assert Comment in admin.site._registry


def post_data(post, is_published):
    """Подготовить данные формы с выбранным статусом публикации."""
    data = {
        'title': post.title, 'text': post.text,
        'pub_date': post.pub_date.isoformat(),
        'category': post.category_id,
    }
    if is_published:
        data['is_published'] = 'on'
    return data


def test_author_creates_draft(user_client, user, client, regression_post):
    """Автор может создать черновик, не видимый другим посетителям."""
    response = user_client.post(
        reverse('blog:create_post'), post_data(regression_post, False),
    )
    assert response.status_code == 302
    draft = Post.objects.latest('pk')
    assert draft.pk != regression_post.pk
    assert draft.author == user
    assert not draft.is_published
    url = reverse('blog:post_detail', args=[draft.pk])
    assert user_client.get(url).status_code == 200
    assert client.get(url).status_code == 404


@pytest.mark.parametrize('published', [False, True])
def test_author_changes_publication_status(
    user_client, client, regression_post, published,
):
    """Форма редактирования сохраняет снятие и возврат публикации."""
    regression_post.is_published = not published
    regression_post.save()
    response = user_client.post(
        reverse('blog:edit_post', args=[regression_post.pk]),
        post_data(regression_post, published),
    )
    assert response.status_code == 302
    regression_post.refresh_from_db()
    assert regression_post.is_published == published
    url = reverse('blog:post_detail', args=[regression_post.pk])
    assert client.get(url).status_code == (200 if published else 404)


def test_deleted_category_keeps_author_pages_working(
    user_client, client, user, regression_post,
):
    """Удалённая категория не ломает страницу поста и профиль автора."""
    regression_post.category.delete()
    regression_post.refresh_from_db()
    assert regression_post.category is None
    detail_url = reverse('blog:post_detail', args=[regression_post.pk])
    profile_url = reverse('blog:profile', args=[user.username])
    for url in (detail_url, profile_url):
        response = user_client.get(url)
        assert response.status_code == 200
        assert 'Без категории' in response.content.decode()
    assert client.get(detail_url).status_code == 404
    assert client.get(profile_url).status_code == 200
    assert client.get(reverse('blog:index')).status_code == 200
    edit_url = reverse('blog:edit_post', args=[regression_post.pk])
    assert user_client.get(edit_url).status_code == 200


def test_deleted_post_returns_custom_404(client, user, regression_post):
    """Удаление поста удаляет комментарии и оставляет страницу 404."""
    comment = Comment.objects.create(
        post=regression_post, author=user, text='Комментарий',
    )
    url = reverse('blog:post_detail', args=[regression_post.pk])
    regression_post.delete()
    assert not Comment.objects.filter(pk=comment.pk).exists()
    response = client.get(url)
    assert response.status_code == 404
    assert 'pages/404.html' in [t.name for t in response.templates]
