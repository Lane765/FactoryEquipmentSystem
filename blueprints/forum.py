"""
论坛蓝图
论坛功能模块
"""
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import current_user, login_required
from database.models import db, ForumSection, ForumPost, ForumReply, Equipment, User
from utils.decorators import admin_required
from datetime import datetime
import bleach
from sqlalchemy import func

forum_bp = Blueprint('forum', __name__, url_prefix='/forum')


@forum_bp.route('/')
@login_required
def index():
    """论坛首页"""
    sections = ForumSection.query.filter_by(is_active=True).order_by(ForumSection.sort_order).all()

    # 获取每个分区的统计信息
    section_stats = {}
    for section in sections:
        post_count = ForumPost.query.filter_by(section_id=section.id, is_approved=True).count()
        latest_post = ForumPost.query.filter_by(
            section_id=section.id,
            is_approved=True
        ).order_by(ForumPost.created_at.desc()).first()

        section_stats[section.id] = {
            'post_count': post_count,
            'latest_post': latest_post
        }

    return render_template('forum/index.html',
                         sections=sections,
                         section_stats=section_stats)


@forum_bp.route('/section/<int:section_id>')
@login_required
def section(section_id):
    """分区帖子列表"""
    section = ForumSection.query.get_or_404(section_id)

    page = request.args.get('page', 1, type=int)
    per_page = 20

    # 获取帖子
    query = ForumPost.query.filter_by(
        section_id=section_id,
        is_approved=True
    )

    # 排序
    sort_by = request.args.get('sort', 'latest')
    if sort_by in {'popular', 'hot'}:
        sort_by = 'popular'
        query = query.order_by(
            ForumPost.is_pinned.desc(),
            ForumPost.like_count.desc(),
            ForumPost.view_count.desc(),
            ForumPost.created_at.desc()
        )
    elif sort_by in {'trending', 'replies'}:
        sort_by = 'trending'
        query = query.order_by(
            ForumPost.is_pinned.desc(),
            func.coalesce(ForumPost.last_reply_at, ForumPost.created_at).desc(),
            ForumPost.reply_count.desc(),
            ForumPost.view_count.desc()
        )
    else:
        sort_by = 'latest'
        query = query.order_by(
            ForumPost.is_pinned.desc(),
            ForumPost.created_at.desc()
        )

    posts = query.paginate(page=page, per_page=per_page, error_out=False)

    return render_template('forum/section.html',
                         section=section,
                         posts=posts,
                         sort_by=sort_by)


@forum_bp.route('/post/<int:post_id>')
@login_required
def post(post_id):
    """帖子详情"""
    post = ForumPost.query.get_or_404(post_id)

    # 增加浏览次数
    post.view_count += 1
    db.session.commit()

    # 获取回复
    page = request.args.get('page', 1, type=int)
    per_page = 20

    replies = ForumReply.query.filter_by(
        post_id=post_id,
        is_approved=True
    ).order_by(ForumReply.created_at).paginate(
        page=page, per_page=per_page, error_out=False
    )

    # 获取作者信息
    author = User.query.get(post.author_id)

    # 获取关联设备信息
    related_equipment = None
    if post.related_equipment_id:
        related_equipment = Equipment.query.get(post.related_equipment_id)

    return render_template('forum/post.html',
                         post=post,
                         author=author,
                         replies=replies,
                         related_equipment=related_equipment)


@forum_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_post():
    """创建帖子"""
    if request.method == 'POST':
        section_id = request.form.get('section_id', type=int)
        title = request.form.get('title')
        content = request.form.get('content')
        related_equipment_id = request.form.get('related_equipment_id', type=int)

        # 清理HTML内容
        clean_content = bleach.clean(
            content,
            tags=['p', 'br', 'strong', 'em', 'u', 'ul', 'ol', 'li', 'code', 'pre'],
            strip=True
        )

        post = ForumPost(
            section_id=section_id,
            author_id=current_user.id,
            title=title,
            content=clean_content,
            related_equipment_id=related_equipment_id if related_equipment_id else None,
            last_reply_at=datetime.now()
        )

        db.session.add(post)
        db.session.commit()

        flash('Post published successfully', 'success')
        return redirect(url_for('forum.post', post_id=post.id))

    sections = ForumSection.query.filter_by(is_active=True).order_by(ForumSection.sort_order).all()

    # 获取用户可操作的设备
    equipment_list = []
    if current_user.role in ['maintenance', 'operator']:
        from database.models import UserPermission
        permissions = UserPermission.query.filter_by(user_id=current_user.id).all()
        equipment_ids = [p.resource_id for p in permissions if p.resource_type == 'equipment']
        if equipment_ids:
            equipment_list = Equipment.query.filter(Equipment.id.in_(equipment_ids)).all()
    elif current_user.role == 'admin':
        equipment_list = Equipment.query.all()

    return render_template('forum/create_post.html',
                         sections=sections,
                         equipment_list=equipment_list,
                         selected_section_id=request.args.get('section_id', type=int))


@forum_bp.route('/post/<int:post_id>/reply', methods=['POST'])
@login_required
def reply_post(post_id):
    """回复帖子"""
    post = ForumPost.query.get_or_404(post_id)

    content = request.form.get('content')
    parent_reply_id = request.form.get('parent_reply_id', type=int)

    # 清理HTML内容
    clean_content = bleach.clean(
        content,
        tags=['p', 'br', 'strong', 'em', 'u', 'code'],
        strip=True
    )

    reply = ForumReply(
        post_id=post_id,
        author_id=current_user.id,
        parent_reply_id=parent_reply_id if parent_reply_id else None,
        content=clean_content
    )

    db.session.add(reply)

    # 更新帖子的回复计数和最后回复时间
    post.reply_count += 1
    post.last_reply_at = datetime.now()

    db.session.commit()

    flash('Reply published successfully', 'success')
    return redirect(url_for('forum.post', post_id=post_id))


@forum_bp.route('/post/<int:post_id>/like', methods=['POST'])
@login_required
def like_post(post_id):
    """点赞帖子"""
    post = ForumPost.query.get_or_404(post_id)
    post.like_count += 1
    db.session.commit()

    return jsonify({'success': True, 'like_count': post.like_count})


@forum_bp.route('/reply/<int:reply_id>/like', methods=['POST'])
@login_required
def like_reply(reply_id):
    """点赞回复"""
    reply = ForumReply.query.get_or_404(reply_id)
    reply.like_count += 1
    db.session.commit()

    return jsonify({'success': True, 'like_count': reply.like_count})


# 管理功能
@forum_bp.route('/admin/posts')
@login_required
@admin_required
def admin_posts():
    """帖子管理（管理员）"""
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', 'all')
    per_page = 20

    query = ForumPost.query

    if status == 'pending':
        query = query.filter_by(is_approved=False)
    elif status == 'approved':
        query = query.filter_by(is_approved=True)

    posts = query.order_by(ForumPost.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template('forum/admin_posts.html',
                         posts=posts,
                         status=status)


@forum_bp.route('/admin/post/<int:post_id>/approve', methods=['POST'])
@login_required
@admin_required
def admin_approve_post(post_id):
    """审核通过帖子"""
    post = ForumPost.query.get_or_404(post_id)
    post.is_approved = True
    db.session.commit()

    flash('Post approved successfully', 'success')
    return redirect(url_for('forum.admin_posts'))


@forum_bp.route('/admin/post/<int:post_id>/pin', methods=['POST'])
@login_required
@admin_required
def admin_pin_post(post_id):
    """置顶帖子"""
    post = ForumPost.query.get_or_404(post_id)
    post.is_pinned = not post.is_pinned
    db.session.commit()

    status = 'pinned' if post.is_pinned else 'unpinned'
    flash(f'Post {status} successfully', 'success')
    return redirect(url_for('forum.post', post_id=post_id))


@forum_bp.route('/admin/post/<int:post_id>/feature', methods=['POST'])
@login_required
@admin_required
def admin_feature_post(post_id):
    """设置精华帖"""
    post = ForumPost.query.get_or_404(post_id)
    post.is_featured = not post.is_featured
    db.session.commit()

    status = 'marked as featured' if post.is_featured else 'removed from featured'
    flash(f'Post {status} successfully', 'success')
    return redirect(url_for('forum.post', post_id=post_id))


@forum_bp.route('/admin/post/<int:post_id>/delete', methods=['POST'])
@login_required
@admin_required
def admin_delete_post(post_id):
    """删除帖子"""
    post = ForumPost.query.get_or_404(post_id)
    section_id = post.section_id

    db.session.delete(post)
    db.session.commit()

    flash('Post deleted successfully', 'success')
    return redirect(url_for('forum.section', section_id=section_id))
