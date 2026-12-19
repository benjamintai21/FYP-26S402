"""Control Layer — System Admin Governance, Moderation, Plan Management & Fairness Auditing."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import or_

try:
    from fairlearn.metrics import demographic_parity_difference, demographic_parity_ratio
    disparate_impact_ratio = demographic_parity_ratio
    from sklearn.metrics import accuracy_score
    FAIRLEARN_AVAILABLE = True
except ImportError:
    FAIRLEARN_AVAILABLE = False

from entities.database import SessionLocal
from entities.models import (
    DailyLog, EducationalArticle, FairnessAudit, Feedback, Product, Recommendation,
    SubscriptionPlan, SystemAuditLog, User, UserProfile, UserSubscription,
)
from controls.audit_control import add_audit_log, resolve_user_pk
from controls.bootstrap_control import MEMBER_ROLES
from controls.pdpa_control import pdpa_classification_ctrl, strip_confidential_fields
from controls.subscription_store_control import _article_payload
from controls.user_profile_control import profile_payload, user_payload


def admin_users_ctrl(args):
    db = SessionLocal()
    try:
        page = int(args.get('page', 1))
        per_page = int(args.get('per_page', 20))
        role_filter = args.get('role')
        search_q = (args.get('q') or '').strip()
        query = db.query(User)
        if role_filter and role_filter in ('registered', 'premium', 'business', 'admin'):
            query = query.filter(User.role == role_filter)
        if search_q:
            like = f'%{search_q}%'
            query = query.filter(or_(User.name.ilike(like), User.email.ilike(like), User.user_id.ilike(like)))
        total = query.count()
        users = query.order_by(User.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        return {
            'users': [strip_confidential_fields(user_payload(u)) for u in users],
            'page': page, 'per_page': per_page, 'total': total,
            'total_pages': (total + per_page - 1) // per_page,
            'pdpaAccessTier': 'tier_2_non_confidential',
        }, 200
    finally:
        db.close()


def admin_user_detail_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user:
            return {'error': 'User not found'}, 404
        result = user_payload(user)
        result['is_active'] = user.is_active
        if user.role in MEMBER_ROLES:
            profile = db.query(UserProfile).filter_by(user_id=user.id).first()
            if profile:
                result.update(profile_payload(profile, include_confidential=False))
        result = strip_confidential_fields(result)
        result['pdpaAccessTier'] = 'tier_2_non_confidential'
        result['confidentialHealthVault'] = 'encrypted_owner_only'
        subscriptions = db.query(UserSubscription).filter_by(user_id=user.id).order_by(UserSubscription.subscription_id.desc()).all()
        result['subscriptions'] = [{
            'plan': s.plan.tier_code if s.plan else None, 'status': s.status,
            'startDate': s.start_date.isoformat(), 'renewalDate': s.renewal_date.isoformat(),
            'cancelledAt': s.cancelled_at.isoformat() if s.cancelled_at else None,
        } for s in subscriptions]
        feedback = db.query(Feedback).filter_by(user_id=user.id).order_by(Feedback.feedback_id.desc()).limit(20).all()
        result['recentFeedback'] = [{
            'id': f.feedback_id, 'clarity': f.clarity_score, 'trust': f.trust_score,
            'comment': f.comment_text, 'isPublic': f.is_public_featured, 'createdAt': f.created_at.isoformat(),
        } for f in feedback]
        return {'user': result}, 200
    finally:
        db.close()


def admin_user_status_ctrl(actor_user_id: str, user_id: str, data):
    if not isinstance(data, dict):
        return {'error': 'status (active, suspended, or deactivated) is required'}, 400
    target_status = data.get('status')
    if target_status is not None:
        if target_status not in ('active', 'suspended', 'deactivated'):
            return {'error': 'status must be active, suspended, or deactivated'}, 400
    elif data.get('is_active') in (True, False):
        target_status = 'active' if data['is_active'] else 'suspended'
    else:
        return {'error': 'status (active, suspended, or deactivated) or is_active (true/false) is required'}, 400

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user:
            return {'error': 'User not found'}, 404
        if user.role == 'admin':
            return {'error': 'Cannot change admin account status'}, 403
        user.account_status = target_status
        user.is_active = (target_status == 'active')
        if not user.is_active:
            user.session_version += 1
        add_audit_log(
            db, actor_user_id=actor_user_id, log_level='INFO', event_type='admin_action',
            endpoint=f'/api/admin/users/{user_id}/status',
            message=f'Admin set user {user.email} status to {target_status}',
        )
        db.commit()
        return {'user': user_payload(user), 'message': f'Account {target_status}.'}, 200
    finally:
        db.close()


def admin_feedback_ctrl(args):
    db = SessionLocal()
    try:
        page = int(args.get('page', 1))
        per_page = int(args.get('per_page', 50))
        query = db.query(Feedback, User).join(User, Feedback.user_id == User.id).order_by(Feedback.created_at.desc())
        total = query.count()
        rows = query.offset((page - 1) * per_page).limit(per_page).all()
        return {
            'feedback': [{
                'id': f.feedback_id,
                'user': {'id': u.user_id, 'email': u.email, 'name': u.name, 'role': u.role},
                'clarity': f.clarity_score, 'trust': f.trust_score, 'comment': f.comment_text,
                'isPublic': f.is_public_featured, 'recommendationId': f.rec_id, 'createdAt': f.created_at.isoformat(),
            } for f, u in rows],
            'page': page, 'per_page': per_page, 'total': total, 'total_pages': (total + per_page - 1) // per_page,
        }, 200
    finally:
        db.close()


def admin_feedback_visibility_ctrl(feedback_id: int, data):
    if not isinstance(data, dict) or not isinstance(data.get('isPublic'), bool):
        return {'error': 'isPublic (true or false) is required'}, 400
    db = SessionLocal()
    try:
        fb = db.query(Feedback).filter_by(feedback_id=feedback_id).first()
        if not fb:
            return {'error': 'Feedback not found'}, 404
        fb.is_public_featured = data['isPublic']
        db.commit()
        return {
            'feedback': {'id': fb.feedback_id, 'isPublic': fb.is_public_featured},
            'message': f'Feedback {"shown on" if fb.is_public_featured else "hidden from"} public page.',
        }, 200
    finally:
        db.close()


def admin_articles_ctrl():
    db = SessionLocal()
    try:
        articles = db.query(EducationalArticle).order_by(EducationalArticle.article_id.desc()).all()
        return {'articles': [_article_payload(a) for a in articles]}, 200
    finally:
        db.close()


def admin_article_status_ctrl(actor_user_id: str, article_id: int, data):
    if not isinstance(data, dict) or data.get('status') not in ('approved', 'rejected'):
        return {'error': 'Status must be approved or rejected'}, 400
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter_by(user_id=actor_user_id).one()
        article = db.query(EducationalArticle).filter_by(article_id=article_id).first()
        if not article:
            return {'error': 'Article not found'}, 404
        article.approval_status = data['status']
        article.reviewed_by = admin_user.id
        if data['status'] == 'approved':
            article.published_at = datetime.now(timezone.utc).replace(tzinfo=None)
        add_audit_log(
            db, actor_pk=admin_user.id, log_level='INFO', event_type='admin_action',
            endpoint=f'/api/admin/articles/{article_id}/status',
            message=f'Admin marked article "{article.title}" as {data["status"]}',
        )
        db.commit()
        return {'article': _article_payload(article)}, 200
    finally:
        db.close()


def admin_plans_ctrl(data, actor_user_id: str | None = None):
    if not isinstance(data, dict) or not data.get('tier_code') or data['tier_code'] not in ('free', 'premium'):
        return {'error': 'Valid tier_code (free or premium) is required'}, 400
    db = SessionLocal()
    try:
        plan = db.query(SubscriptionPlan).filter_by(tier_code=data['tier_code']).first()
        if not plan:
            return {'error': 'Plan not found'}, 404
        if 'plan_name' in data and isinstance(data['plan_name'], str) and data['plan_name'].strip():
            plan.plan_name = data['plan_name'].strip()
        if 'price_monthly' in data:
            try:
                price = Decimal(str(data['price_monthly']))
                if not price.is_finite() or price < 0 or price > Decimal('9999.99') or price.as_tuple().exponent < -2:
                    raise ValueError
                plan.price_monthly = price
                if plan.tier_code == 'premium':
                    prod_m = db.query(Product).filter_by(product_code='subscription_premium_monthly').first()
                    if prod_m:
                        prod_m.price_cents = int(round(price * 100))
            except (InvalidOperation, ValueError):
                return {'error': 'Invalid price'}, 400
        if 'price_annual' in data:
            try:
                annual = Decimal(str(data['price_annual']))
                if not annual.is_finite() or annual < 0 or annual > Decimal('9999.99') or annual.as_tuple().exponent < -2:
                    raise ValueError
                if plan.tier_code == 'premium':
                    prod_a = db.query(Product).filter_by(product_code='subscription_premium_annual').first()
                    if prod_a:
                        prod_a.price_cents = int(round(annual * 100))
                    else:
                        db.add(Product(
                            product_code='subscription_premium_annual',
                            product_type='subscription',
                            title='Healthy360 Plus (Annual)',
                            description='Annual premium subscription unlocking all premium tools.',
                            content_json={'billing_period': 'annual', 'days': 365},
                            price_cents=int(round(annual * 100)),
                            currency=plan.currency or 'SGD',
                            is_active=True,
                            premium_only=True,
                        ))
            except (InvalidOperation, ValueError):
                return {'error': 'Invalid annual price'}, 400
        if 'currency' in data and isinstance(data['currency'], str) and len(data['currency']) == 3:
            plan.currency = data['currency'].upper()
        if 'benefits' in data and isinstance(data['benefits'], list):
            plan.benefits_json = [str(b).strip() for b in data['benefits'] if isinstance(b, str) and b.strip()]
        if 'is_active' in data and isinstance(data['is_active'], bool):
            plan.is_active = data['is_active']
        plan.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        add_audit_log(
            db, actor_user_id=actor_user_id, log_level='INFO', event_type='admin_action',
            endpoint='/api/admin/plans',
            message=f'Updated {plan.tier_code} subscription plan pricing/details',
        )
        db.commit()
        annual_out = 0.0
        if plan.tier_code == 'premium':
            prod_a = db.query(Product).filter_by(product_code='subscription_premium_annual').first()
            annual_out = round(float(prod_a.price_cents) / 100.0, 2) if (prod_a and prod_a.price_cents is not None) else 95.0
        return {'plan': {
            'tierCode': plan.tier_code, 'planName': plan.plan_name,
            'priceMonthly': float(plan.price_monthly),
            'priceAnnual': annual_out,
            'annualPrice': annual_out,
            'currency': plan.currency,
            'benefits': plan.benefits_json, 'isActive': plan.is_active,
        }}, 200
    finally:
        db.close()


def _biometric_reference_tier(log_entry: DailyLog) -> int:
    """Compute the deterministic physiological reference tier (0/1/2) from logged biometrics."""
    sleep = float(log_entry.sleep) if log_entry.sleep is not None else 7.0
    hr = float(log_entry.heart_rate) if log_entry.heart_rate is not None else 70.0
    fatigue = float(log_entry.fatigue) if log_entry.fatigue is not None else 5.0
    steps = float(log_entry.steps) if log_entry.steps is not None else 7500.0
    score = (
        0.40 * (sleep - 7.0) / 1.2
        - 0.25 * (hr - 70.0) / 8.0
        - 0.30 * (fatigue - 5.0) / 2.0
        + 0.10 * (steps - 7500.0) / 3000.0
    )
    if score < -0.35:
        return 0
    if score < 0.45:
        return 1
    return 2


def admin_fairness_audit_ctrl(actor_user_id: str, subgroup_dim: str):
    if not FAIRLEARN_AVAILABLE:
        return {'error': 'Fairlearn not available'}, 503
    if subgroup_dim not in ('age_bracket', 'activity_tier'):
        return {'error': 'Dimension must be age_bracket or activity_tier'}, 400

    db = SessionLocal()
    try:
        rows = db.query(Recommendation, DailyLog, UserProfile, User).join(
            DailyLog, Recommendation.log_id == DailyLog.log_id
        ).join(
            UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
        ).join(
            User, UserProfile.user_id == User.id
        ).filter(
            Recommendation.predicted_plan.isnot(None), User.role.in_(MEMBER_ROLES)
        ).all()

        if len(rows) < 10:
            return {'error': 'Insufficient data for fairness audit (minimum 10 recommendations)'}, 400

        y_true_tier, y_pred_tier, sensitive_features = [], [], []
        plan_map = {'Active Recovery': 0, 'Moderate Cardio': 1, 'High-Intensity Training': 2}
        for rec, log_entry, profile, _ in rows:
            pred_plan = plan_map.get(rec.predicted_plan)
            if pred_plan is None:
                continue
            ref_plan = _biometric_reference_tier(log_entry)
            y_true_tier.append(ref_plan)
            y_pred_tier.append(pred_plan)
            subgroup_val = profile.age_bracket if subgroup_dim == 'age_bracket' else profile.activity_tier
            sensitive_features.append(subgroup_val or 'Unspecified')

        if len(set(sensitive_features)) < 2:
            return {'error': 'Need at least two distinct subgroups'}, 400

        import math
        import numpy as np

        y_true_arr = np.array(y_true_tier, dtype=int)
        y_pred_arr = np.array(y_pred_tier, dtype=int)
        # Fairlearn parity evaluates active workout progression (Moderate/HIIT = 1) vs Active Recovery (0)
        y_true_bin = (y_true_arr > 0).astype(int)
        y_pred_bin = (y_pred_arr > 0).astype(int)
        sensitive = np.array(sensitive_features)

        dp_diff_raw = float(demographic_parity_difference(y_true_bin, y_pred_bin, sensitive_features=sensitive))
        di_ratio_raw = float(disparate_impact_ratio(y_true_bin, y_pred_bin, sensitive_features=sensitive))
        dp_diff = 0.0 if (math.isnan(dp_diff_raw) or math.isinf(dp_diff_raw)) else round(min(max(dp_diff_raw, -9.9999), 9.9999), 4)
        di_ratio = 1.0 if (math.isnan(di_ratio_raw) or math.isinf(di_ratio_raw)) else round(min(max(di_ratio_raw, 0.0), 9.9999), 4)

        subgroup_metrics = {}
        for subgroup in np.unique(sensitive):
            mask = sensitive == subgroup
            cnt = int(np.sum(mask))
            if cnt > 0:
                sub_preds = y_pred_arr[mask]
                subgroup_metrics[str(subgroup)] = {
                    'count': cnt,
                    'accuracy': round(float(accuracy_score(y_true_arr[mask], sub_preds)), 4),
                    'positive_rate': round(float(np.mean(sub_preds > 0)), 4),
                    'active_recovery': int(np.sum(sub_preds == 0)),
                    'moderate_cardio': int(np.sum(sub_preds == 1)),
                    'high_intensity': int(np.sum(sub_preds == 2)),
                }

        parity_status = 'PASS' if di_ratio >= 0.80 and abs(dp_diff) <= 0.15 else 'REVIEW_NEEDED'
        admin_pk = resolve_user_pk(db, actor_user_id)
        audit = FairnessAudit(
            run_by_admin_id=admin_pk,
            subgroup_dimension=subgroup_dim,
            demographic_parity_diff=dp_diff,
            disparate_impact_ratio=di_ratio,
            subgroup_metrics_json=subgroup_metrics,
            sample_size=len(y_pred_arr),
        )
        db.add(audit)
        db.flush()
        add_audit_log(
            db, actor_pk=admin_pk, log_level='INFO' if parity_status == 'PASS' else 'WARN',
            event_type='admin_action', endpoint='/api/admin/fairness-audit',
            message=f'Fairlearn audit ({subgroup_dim}, n={len(y_pred_arr)}): DIR={di_ratio:.4f}, DPD={dp_diff:.4f} [{parity_status}]',
            metadata_json={'audit_id': audit.fairness_id, 'dimension': subgroup_dim, 'status': parity_status},
        )
        db.commit()
        return {
            'dimension': subgroup_dim,
            'demographicParityDifference': dp_diff,
            'disparateImpactRatio': di_ratio,
            'parityStatus': parity_status,
            'overallAccuracy': round(float(accuracy_score(y_true_arr, y_pred_arr)), 4),
            'subgroupMetrics': subgroup_metrics,
            'sampleSize': len(y_pred_arr),
            'auditId': audit.fairness_id,
            'createdAt': audit.created_at.isoformat() if audit.created_at else datetime.now(timezone.utc).isoformat(),
        }, 200
    finally:
        db.close()


def admin_fairness_history_ctrl():
    db = SessionLocal()
    try:
        rows = db.query(FairnessAudit).order_by(FairnessAudit.fairness_id.desc()).limit(15).all()
        history = []
        for a in rows:
            dp_val = float(a.demographic_parity_diff)
            di_val = float(a.disparate_impact_ratio)
            history.append({
                'auditId': a.fairness_id,
                'dimension': a.subgroup_dimension,
                'demographicParityDifference': dp_val,
                'disparateImpactRatio': di_val,
                'parityStatus': 'PASS' if di_val >= 0.80 and abs(dp_val) <= 0.15 else 'REVIEW_NEEDED',
                'sampleSize': a.sample_size,
                'subgroupMetrics': a.subgroup_metrics_json,
                'createdAt': a.created_at.isoformat() if a.created_at else None,
            })
        return {'audits': history}, 200
    finally:
        db.close()


def admin_logs_ctrl(args):
    db = SessionLocal()
    try:
        page = int(args.get('page', 1))
        per_page = int(args.get('per_page', 50))
        level_filter = args.get('level')
        event_filter = args.get('event')
        query = db.query(SystemAuditLog)
        if level_filter and level_filter in ('INFO', 'WARN', 'ERROR'):
            query = query.filter(SystemAuditLog.log_level == level_filter)
        if event_filter and event_filter in ('inference', 'imputation', 'api_error', 'auth_event', 'admin_action'):
            query = query.filter(SystemAuditLog.event_type == event_filter)
        total = query.count()
        logs = query.order_by(SystemAuditLog.audit_id.desc()).offset((page - 1) * per_page).limit(per_page).all()

        actor_pks = {l.actor_user_id for l in logs if isinstance(l.actor_user_id, int)}
        actor_map = {}
        if actor_pks:
            for u in db.query(User).filter(User.id.in_(actor_pks)).all():
                actor_map[u.id] = f'{u.email} ({u.role})'

        return {
            'logs': [{
                'id': log.audit_id,
                'actor': log.actor_user_id,
                'actorLabel': actor_map.get(log.actor_user_id, str(log.actor_user_id) if log.actor_user_id else 'system'),
                'level': log.log_level,
                'event': log.event_type,
                'endpoint': log.endpoint,
                'latencyMs': log.latency_ms,
                'message': log.message,
                'metadata': log.metadata_json,
                'createdAt': log.created_at.isoformat() if log.created_at else None,
            } for log in logs],
            'page': page, 'per_page': per_page, 'total': total, 'total_pages': (total + per_page - 1) // per_page,
        }, 200
    finally:
        db.close()


def admin_pdpa_audit_ctrl():
    """Return the PDPA Two-Tier classification plus live aggregate governance counts (no PII/conditions)."""
    return pdpa_classification_ctrl(include_live_stats=True)
