from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.constants import POSTS_BY_PAGE
from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Post, User


def visible_posts(owner=None):
    """Автор видит свои скрытые записи в профиле и по прямой ссылке."""
    condition = Q(
        is_archived=False, is_published=True, category__is_published=True,
        pub_date__lte=timezone.now(),
    )
    if owner and owner.is_authenticated:
        condition |= Q(author=owner)
    return Post.objects.filter(condition).select_related(
        'author', 'category', 'location'
    )


def post_page(request, posts):
    posts = posts.annotate(comment_count=Count('comments')).order_by(
        '-pub_date', '-pk'
    )
    return Paginator(posts, POSTS_BY_PAGE).get_page(request.GET.get('page'))


def index(request):
    return render(request, 'blog/index.html', {
        'page_obj': post_page(request, visible_posts()),
    })


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True
    )
    posts = visible_posts().filter(category=category)
    return render(request, 'blog/category.html', {
        'category': category,
        'page_obj': post_page(request, posts),
    })


def profile(request, username):
    author = get_object_or_404(User, username=username)
    posts = visible_posts(request.user).filter(
        author=author, is_archived=False
    )
    return render(request, 'blog/author_profile.html', {
        'profile': author, 'page_obj': post_page(request, posts),
    })


@login_required
def edit_profile(request):
    form = ProfileForm(
        request.POST if request.method == 'POST' else None,
        instance=request.user,
    )
    if form.is_valid():
        author = form.save()
        return redirect('blog:profile', username=author.username)
    return render(request, 'blog/user.html', {'form': form})


def render_detail(request, post, form):
    return render(request, 'blog/post_detail.html', {
        'post': post,
        'comments': post.comments.select_related('author'),
        'form': form,
    })


def post_detail(request, post_id):
    post = get_object_or_404(visible_posts(request.user), pk=post_id)
    return render_detail(request, post, CommentForm())


@login_required
def post_form(request, post_id=None):
    post = None
    if post_id is not None:
        post = get_object_or_404(Post, pk=post_id)
        if post.author_id != request.user.pk:
            return redirect('blog:post_detail', post_id=post_id)
    form = PostForm(
        request.POST if request.method == 'POST' else None,
        request.FILES or None, instance=post,
    )
    if form.is_valid():
        saved = form.save(commit=False)
        saved.author = request.user
        saved.save()
        if post is None:
            return redirect('blog:profile', username=request.user.username)
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id, author=request.user)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    form = PostForm(instance=post)
    return render(request, 'blog/create.html', {'form': form})


@login_required
@require_POST
def add_comment(request, post_id):
    post = get_object_or_404(visible_posts(request.user), pk=post_id)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return render_detail(request, post, form)
    comment = form.save(commit=False)
    comment.post = post
    comment.author = request.user
    comment.save()
    return redirect('blog:post_detail', post_id=post_id)


@login_required
def manage_comment(request, post_id, comment_id, delete=False):
    post = get_object_or_404(visible_posts(request.user), pk=post_id)
    comment = get_object_or_404(
        post.comments, pk=comment_id, author=request.user
    )
    if delete:
        if request.method == 'POST':
            comment.delete()
            return redirect('blog:post_detail', post_id=post_id)
        return render(request, 'blog/comment.html', {'comment': comment})
    form = CommentForm(
        request.POST if request.method == 'POST' else None, instance=comment
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {
        'form': form, 'comment': comment,
    })


@login_required
def archive(request):
    posts = Post.objects.filter(
        author=request.user, is_archived=True
    ).select_related('author', 'category', 'location')
    return render(request, 'blog/archive.html', {
        'page_obj': post_page(request, posts),
    })


@login_required
@require_POST
def set_archive(request, post_id, archived):
    post = get_object_or_404(Post, pk=post_id, author=request.user)
    post.is_archived = archived
    post.save(update_fields=['is_archived'])
    if archived:
        return redirect('blog:archive')
    return redirect('blog:post_detail', post_id=post_id)
