"""
知识库蓝图
知识库管理功能
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import current_user, login_required
from database.models import db, KnowledgeCategory, KnowledgeArticle, KnowledgeFeedback, User
from utils.decorators import admin_required
from datetime import datetime
import bleach

knowledge_bp = Blueprint('knowledge', __name__, url_prefix='/knowledge')


@knowledge_bp.route('/')
@login_required
def index():
    """知识库首页"""
    # 获取所有分类
    categories = KnowledgeCategory.query.order_by(KnowledgeCategory.sort_order).all()

    # 过滤当前用户可查看的分类
    user_categories = []
    for cat in categories:
        if cat.view_roles and current_user.role in cat.view_roles:
            user_categories.append(cat)

    # 获取每个分类下的文章数量
    category_stats = {}
    for cat in user_categories:
        count = KnowledgeArticle.query.filter_by(
            category_id=cat.id,
            status='approved'
        ).count()
        category_stats[cat.id] = count

    # 获取推荐文章
    featured_articles = KnowledgeArticle.query.filter_by(
        is_featured=True,
        status='approved'
    ).order_by(KnowledgeArticle.view_count.desc()).limit(6).all()

    # 最新文章
    recent_articles = KnowledgeArticle.query.filter_by(
        status='approved'
    ).order_by(KnowledgeArticle.published_at.desc()).limit(10).all()

    return render_template('knowledge/index.html',
                         categories=user_categories,
                         category_stats=category_stats,
                         featured_articles=featured_articles,
                         recent_articles=recent_articles)


@knowledge_bp.route('/category/<int:category_id>')
@login_required
def category(category_id):
    """分类文章列表"""
    category = KnowledgeCategory.query.get_or_404(category_id)

    # 检查权限
    if category.view_roles and current_user.role not in category.view_roles:
        flash('You do not have permission to view this category', 'danger')
        return redirect(url_for('knowledge.index'))

    # 获取文章
    page = request.args.get('page', 1, type=int)
    per_page = 20

    query = KnowledgeArticle.query.filter_by(
        category_id=category_id,
        status='approved'
    )

    # 搜索功能
    search_query = request.args.get('q', '')
    if search_query:
        query = query.filter(
            db.or_(
                KnowledgeArticle.title.contains(search_query),
                KnowledgeArticle.content.contains(search_query)
            )
        )

    articles = query.order_by(KnowledgeArticle.published_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template('knowledge/category.html',
                         category=category,
                         articles=articles,
                         search_query=search_query)


@knowledge_bp.route('/article/<int:article_id>')
@login_required
def article(article_id):
    """文章详情"""
    article = KnowledgeArticle.query.get_or_404(article_id)

    # 检查权限
    category = KnowledgeCategory.query.get(article.category_id)
    if category.view_roles and current_user.role not in category.view_roles:
        flash('You do not have permission to view this article', 'danger')
        return redirect(url_for('knowledge.index'))

    # 增加浏览次数
    article.view_count += 1
    db.session.commit()

    # 获取相关文章
    related_articles = KnowledgeArticle.query.filter(
        KnowledgeArticle.category_id == article.category_id,
        KnowledgeArticle.id != article.id,
        KnowledgeArticle.status == 'approved'
    ).order_by(KnowledgeArticle.view_count.desc()).limit(5).all()

    feedback_query = KnowledgeFeedback.query.filter_by(article_id=article.id)
    if current_user.role != 'admin':
        feedback_query = feedback_query.filter(
            db.or_(
                KnowledgeFeedback.user_id == current_user.id,
                KnowledgeFeedback.status == 'approved'
            )
        )
    feedback_entries = feedback_query.order_by(KnowledgeFeedback.created_at.desc()).all()
    show_feedback_form = request.args.get('show_feedback') == '1'
    highlight_feedback_id = request.args.get('highlight_feedback', type=int)

    return render_template('knowledge/article.html',
                          article=article,
                          category=category,
                          related_articles=related_articles,
                          feedback_entries=feedback_entries,
                          show_feedback_form=show_feedback_form,
                          highlight_feedback_id=highlight_feedback_id)


@knowledge_bp.route('/search')
@login_required
def search():
    """全局搜索"""
    query_str = request.args.get('q', '')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    if query_str:
        query = KnowledgeArticle.query.filter(
            KnowledgeArticle.status == 'approved',
            db.or_(
                KnowledgeArticle.title.contains(query_str),
                KnowledgeArticle.content.contains(query_str)
            )
        )

        articles = query.order_by(KnowledgeArticle.view_count.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
    else:
        articles = None

    return render_template('knowledge/search.html',
                         articles=articles,
                         query=query_str)


# 管理功能
@knowledge_bp.route('/admin/articles')
@login_required
@admin_required
def admin_articles():
    """文章管理（管理员）"""
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all')
    per_page = 20

    query = KnowledgeArticle.query

    if status != 'all':
        query = query.filter_by(status=status)

    articles = query.order_by(KnowledgeArticle.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template('knowledge/admin_articles.html',
                         articles=articles,
                         status=status)


@knowledge_bp.route('/admin/article/create', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_create_article():
    """创建文章"""
    if request.method == 'POST':
        category_id = request.form.get('category_id', type=int)
        title = request.form.get('title')
        content = request.form.get('content')
        equipment_type = request.form.get('equipment_type')
        workshop = request.form.get('workshop')
        is_featured = request.form.get('is_featured') == '1'

        # 清理HTML内容
        clean_content = bleach.clean(content, tags=['p', 'br', 'strong', 'em', 'u', 'h1', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'code', 'pre'], strip=True)

        article = KnowledgeArticle(
            category_id=category_id,
            title=title,
            content=clean_content,
            equipment_type=equipment_type,
            workshop=workshop,
            is_featured=is_featured,
            author_id=current_user.id,
            reviewer_id=current_user.id,
            status='approved',
            published_at=datetime.now()
        )

        db.session.add(article)
        db.session.commit()

        flash('Article created successfully', 'success')
        return redirect(url_for('knowledge.article', article_id=article.id))

    categories = KnowledgeCategory.query.order_by(KnowledgeCategory.sort_order).all()
    return render_template('knowledge/admin_edit_article.html',
                         article=None,
                         categories=categories)


@knowledge_bp.route('/admin/article/<int:article_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_edit_article(article_id):
    """编辑文章"""
    article = KnowledgeArticle.query.get_or_404(article_id)

    if request.method == 'POST':
        article.category_id = request.form.get('category_id', type=int)
        article.title = request.form.get('title')
        article.content = bleach.clean(request.form.get('content'), tags=['p', 'br', 'strong', 'em', 'u', 'h1', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'code', 'pre'], strip=True)
        article.equipment_type = request.form.get('equipment_type')
        article.workshop = request.form.get('workshop')
        article.is_featured = request.form.get('is_featured') == '1'
        article.version += 1

        db.session.commit()

        flash('Article updated successfully', 'success')
        return redirect(url_for('knowledge.article', article_id=article.id))

    categories = KnowledgeCategory.query.order_by(KnowledgeCategory.sort_order).all()
    return render_template('knowledge/admin_edit_article.html',
                         article=article,
                         categories=categories)


@knowledge_bp.route('/admin/article/<int:article_id>/delete', methods=['POST'])
@login_required
@admin_required
def admin_delete_article(article_id):
    """删除文章"""
    article = KnowledgeArticle.query.get_or_404(article_id)
    db.session.delete(article)
    db.session.commit()

    flash('Article deleted successfully', 'success')
    return redirect(url_for('knowledge.admin_articles'))


# 反馈功能
@knowledge_bp.route('/article/<int:article_id>/feedback', methods=['POST'])
@login_required
def submit_feedback(article_id):
    """提交反馈"""
    KnowledgeArticle.query.get_or_404(article_id)

    feedback_type = (request.form.get('feedback_type') or '').strip()
    content = (request.form.get('content') or '').strip()

    if feedback_type not in {'suggestion', 'correction', 'addition'}:
        flash('Please select a valid feedback type', 'danger')
        return redirect(url_for('knowledge.article', article_id=article_id, show_feedback='1', _anchor='feedback-form'))

    if not content:
        flash('Feedback content cannot be empty', 'danger')
        return redirect(url_for('knowledge.article', article_id=article_id, show_feedback='1', _anchor='feedback-form'))

    feedback = KnowledgeFeedback(
        article_id=article_id,
        user_id=current_user.id,
        feedback_type=feedback_type,
        content=content
    )

    db.session.add(feedback)
    db.session.commit()

    flash('Feedback submitted successfully. Thank you for your input.', 'success')
    return redirect(url_for(
        'knowledge.article',
        article_id=article_id,
        show_feedback='1',
        highlight_feedback=feedback.id,
        _anchor='feedback-section'
    ))


@knowledge_bp.route('/article/<int:article_id>/helpful', methods=['POST'])
@login_required
def mark_helpful(article_id):
    """标记文章有帮助"""
    article = KnowledgeArticle.query.get_or_404(article_id)
    article.helpful_count += 1
    db.session.commit()

    return jsonify({'success': True, 'helpful_count': article.helpful_count})
