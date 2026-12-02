"""Проверки маршрутов профиля и пограничных сценариев форм."""

import pytest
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
    """Гость перенаправляется к посту, не изменяя его."""
    response = getattr(client, method)(
        reverse('blog:edit_post', args=[regression_post.pk]),
    )
    assert response.status_code == 302
    assert response.url == reverse(
        'blog:post_detail', args=[regression_post.pk],
    )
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
