"""Публикации, комментарии и профили пользователей."""

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post

POSTS_PER_PAGE = 10


def post_queryset():
    """Выбрать публикации со связями и количеством комментариев."""
    return Post.objects.select_related(
        'author', 'category', 'location',
    ).annotate(comment_count=Count('comments')).order_by('-pub_date', '-pk')


def published_posts():
    """Выбрать опубликованные посты с наступившей датой."""
    return post_queryset().filter(
        is_published=True, category__is_published=True,
        pub_date__lte=timezone.now(),
    )


def page(request, posts):
    """Вернуть страницу списка с десятью публикациями."""
    return Paginator(posts, POSTS_PER_PAGE).get_page(request.GET.get('page'))


def accessible_post(request, post_id):
    """Разрешить автору просмотр скрытых и отложенных постов."""
    post = get_object_or_404(post_queryset(), pk=post_id)
    if post.author_id != request.user.pk:
        return get_object_or_404(published_posts(), pk=post_id)
    return post


def index(request):
    """Показать ленту опубликованных записей."""
    return render(request, 'blog/index.html', {
        'page_obj': page(request, published_posts()),
    })


def category_posts(request, category_slug):
    """Показать публикации доступной категории."""
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True,
    )
    return render(request, 'blog/category.html', {
        'category': category,
        'page_obj': page(request, published_posts().filter(category=category)),
    })


def post_detail(request, post_id):
    """Показать публикацию, комментарии и форму ответа."""
    post = accessible_post(request, post_id)
    return render(request, 'blog/detail.html', {
        'post': post, 'form': CommentForm(),
        'comments': post.comments.select_related('author'),
    })


def profile(request, username):
    """Показать профиль и доступные посетителю публикации."""
    user = get_object_or_404(get_user_model(), username=username)
    posts = post_queryset() if request.user == user else published_posts()
    return render(request, 'blog/profile.html', {
        'profile': user,
        'page_obj': page(request, posts.filter(author=user)),
    })


@login_required
def edit_profile(request):
    """Разрешить изменение только собственного профиля."""
    form = ProfileForm(
        request.POST if request.method == 'POST' else None,
        instance=request.user,
    )
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        return redirect('blog:profile', username=user.username)
    return render(request, 'blog/user.html', {'form': form})


class RegistrationView(CreateView):
    form_class = UserCreationForm
    template_name = 'registration/registration_form.html'
    success_url = reverse_lazy('login')


@login_required
def create_post(request):
    """Создать публикацию от имени текущего пользователя."""
    form = PostForm(
        request.POST if request.method == 'POST' else None,
        request.FILES or None,
    )
    if request.method == 'POST' and form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def edit_post(request, post_id):
    """Разрешить автору изменить публикацию."""
    post = get_object_or_404(Post, pk=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    form = PostForm(
        request.POST if request.method == 'POST' else None,
        request.FILES or None, instance=post,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def delete_post(request, post_id):
    """Подтвердить удаление поста и удалить его по POST-запросу."""
    post = get_object_or_404(Post, pk=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {
        'form': PostForm(instance=post),
    })


@login_required
def add_comment(request, post_id):
    """Добавить комментарий к доступной публикации."""
    post = accessible_post(request, post_id)
    form = CommentForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        comment = form.save(commit=False)
        comment.author = request.user
        comment.post = post
        comment.save()
    elif request.method == 'POST':
        return render(request, 'blog/detail.html', {
            'post': post, 'form': form,
            'comments': post.comments.select_related('author'),
        })
    return redirect('blog:post_detail', post_id=post_id)


@login_required
def edit_comment(request, post_id, comment_id):
    """Разрешить автору изменить свой комментарий."""
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    form = CommentForm(
        request.POST if request.method == 'POST' else None, instance=comment,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {
        'form': form, 'comment': comment,
    })


@login_required
def delete_comment(request, post_id, comment_id):
    """Удалить собственный комментарий после подтверждения."""
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})
