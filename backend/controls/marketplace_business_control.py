"""Control Layer — Marketplace, Challenges, Cohorts & Business Portal Controllers."""
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import io
import uuid

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from entities.database import SessionLocal
from entities.models import (
    ActivityLog, BusinessEvent, BusinessPost, BusinessService, Challenge,
    ChallengeEntry, Cohort, CohortMember, Consent, DailyLog, EducationalArticle,
    EventNotification, EventRegistration, Product, ServiceReservation, User, UserProfile,
)
from controls.subscription_store_control import _article_payload, _award_points

BUSINESS_MODELS = {'services': BusinessService, 'events': BusinessEvent, 'posts': BusinessPost}


def business_payload(resource, item):
    if resource == 'services':
        return {'id': item.service_id, 'title': item.title, 'category': item.category,
                'description': item.description, 'price': float(item.price),
                'schedule': item.schedule_info, 'active': item.is_active}
    if resource == 'events':
        return {'id': item.event_id, 'title': item.title, 'description': item.description,
                'dateTime': item.event_datetime.isoformat(timespec='minutes'), 'venue': item.venue,
                'capacity': item.capacity, 'status': item.status}
    return {'id': item.post_id, 'title': item.title, 'body': item.body, 'type': item.post_type,
            'expiresAt': item.expires_at.isoformat(timespec='minutes') if item.expires_at else None}


def validate_business_item(resource, data):
    if not isinstance(data, dict):
        raise ValueError('An item object is required')
    title = data.get('title')
    if not isinstance(title, str) or not title.strip() or len(title) > (180 if resource == 'posts' else 150):
        raise ValueError('A valid title is required')
    content_key = 'body' if resource == 'posts' else 'description'
    content = data.get(content_key)
    if not isinstance(content, str) or not content.strip() or len(content) > 5000:
        raise ValueError('Description must contain 1 to 5000 characters')
    if resource == 'services':
        category, schedule = data.get('category'), data.get('schedule')
        if category not in ('personal_training', 'group_class', 'gym_membership', 'wellness_program'):
            raise ValueError('Invalid service category')
        if not isinstance(schedule, str) or not schedule.strip() or len(schedule) > 255:
            raise ValueError('A valid schedule is required')
        try:
            price = Decimal(str(data.get('price')))
            if not price.is_finite() or not 0 <= price <= Decimal('999999.99') or price.as_tuple().exponent < -2:
                raise ValueError('Invalid price')
        except (InvalidOperation, TypeError):
            raise ValueError('Invalid price')
        return {'title': title.strip(), 'description': content.strip(), 'category': category,
                'schedule_info': schedule.strip(), 'price': price}
    if resource == 'events':
        venue, capacity = data.get('venue'), data.get('capacity')
        if not isinstance(venue, str) or not venue.strip() or len(venue) > 255:
            raise ValueError('A valid venue is required')
        if isinstance(capacity, bool) or not isinstance(capacity, int) or not 1 <= capacity <= 100000:
            raise ValueError('Invalid capacity')
        try:
            event_date = datetime.fromisoformat(data.get('dateTime', ''))
            if event_date.tzinfo is not None:
                raise ValueError('Time zones are not supported')
        except (TypeError, ValueError):
            raise ValueError('A valid local date and time is required')
        return {'title': title.strip(), 'description': content.strip(), 'venue': venue.strip(),
                'capacity': capacity, 'event_datetime': event_date}
    if data.get('type') not in ('tip', 'promotion', 'announcement'):
        raise ValueError('Invalid post type')
    expires = data.get('expiresAt')
    try:
        expires_at = datetime.fromisoformat(expires) if expires else None
        if expires_at and expires_at.tzinfo is not None:
            raise ValueError('Time zones are not supported')
    except (TypeError, ValueError):
        raise ValueError('Invalid expiry date')
    return {'title': title.strip(), 'body': content.strip(), 'post_type': data['type'], 'expires_at': expires_at}


def challenge_payload(challenge):
    return {'id': challenge.challenge_id, 'title': challenge.title, 'metric': challenge.metric_type,
            'target': challenge.target_value, 'startDate': challenge.start_date.isoformat(),
            'endDate': challenge.end_date.isoformat()}


def business_items_ctrl(user_id: str, resource: str, method: str, data=None):
    model = BUSINESS_MODELS.get(resource)
    if model is None:
        return {'error': 'Unknown resource'}, 404
    values = None
    if method == 'POST':
        try:
            values = validate_business_item(resource, data)
        except ValueError as err:
            return {'error': str(err)}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if values is not None:
            item = model(business_user_id=user.id, **values)
            db.add(item)
            db.commit()
            return {'item': business_payload(resource, item)}, 201
        items = db.query(model).filter_by(business_user_id=user.id).all()
        if resource == 'services':
            items = [item for item in items if item.is_active]
        return {'items': [business_payload(resource, item) for item in items]}, 200
    finally:
        db.close()


def business_item_ctrl(user_id: str, resource: str, item_id: int, method: str, data=None):
    model = BUSINESS_MODELS.get(resource)
    if model is None:
        return {'error': 'Unknown resource'}, 404
    values = None
    if method == 'PUT':
        try:
            values = validate_business_item(resource, data)
        except ValueError as err:
            return {'error': str(err)}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        item = db.query(model).filter_by(business_user_id=user.id).filter(
            model.__table__.primary_key.columns.values()[0] == item_id
        ).with_for_update().first()
        if not item or (resource == 'services' and not item.is_active):
            return {'error': 'Item not found'}, 404
        if method == 'DELETE':
            if resource == 'services':
                item.is_active = False
            elif resource == 'events':
                if item.status != 'scheduled':
                    return {'error': 'Only scheduled events can be cancelled'}, 400
                item.status = 'cancelled'
            else:
                db.delete(item)
            if resource == 'events':
                registrations = db.query(EventRegistration).filter_by(event_id=item.event_id).all()
                db.add_all([EventNotification(event_id=item.event_id, user_id=reg.user_id,
                                              message=f'Event cancelled: {item.title}') for reg in registrations])
            db.commit()
            return {'message': 'Item removed' if resource != 'events' else 'Event cancelled'}, 200
        if resource == 'events' and item.status != 'scheduled':
            return {'error': 'Only scheduled events can be edited'}, 400
        registrations = []
        if resource == 'events':
            registrations = db.query(EventRegistration).filter_by(event_id=item.event_id).all()
            if values['capacity'] < len(registrations):
                return {'error': 'Capacity cannot be below the number of registered attendees'}, 400
        for key, value in values.items():
            setattr(item, key, value)
        if resource == 'events':
            db.add_all([EventNotification(event_id=item.event_id, user_id=reg.user_id,
                                          message=f'Event updated: {item.title}. Check the latest details.') for reg in registrations])
        db.commit()
        return {'item': business_payload(resource, item)}, 200
    finally:
        db.close()


def business_event_registrations_ctrl(user_id: str, event_id: int):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        event = db.query(BusinessEvent).filter_by(event_id=event_id, business_user_id=user.id).first()
        if not event:
            return {'error': 'Event not found'}, 404
        registrations = db.query(EventRegistration, User).join(
            User, EventRegistration.user_id == User.id
        ).filter(EventRegistration.event_id == event_id).all()
        return {
            'event': business_payload('events', event),
            'registrations': [{
                'id': reg.reg_id,
                'user': {'name': u.name, 'email': u.email},
                'registeredAt': reg.registered_at.isoformat() if hasattr(reg, 'registered_at') and reg.registered_at else None,
            } for reg, u in registrations],
            'count': len(registrations),
        }, 200
    finally:
        db.close()


def business_challenges_ctrl(user_id: str, method: str, data=None):
    if method == 'POST':
        if not isinstance(data, dict):
            return {'error': 'Challenge details are required'}, 400
        title, target = data.get('title'), data.get('target')
        metric = (data.get('metric') or 'steps').strip()
        if metric not in ('steps', 'workouts', 'active_minutes', 'sleep_consistency'):
            return {'error': 'metric must be steps, workouts, active_minutes, or sleep_consistency'}, 400
        if not isinstance(title, str) or not title.strip() or len(title) > 150:
            return {'error': 'A valid title is required'}, 400
        if isinstance(target, bool) or not isinstance(target, int) or not 1 <= target <= 2000000000:
            return {'error': 'A positive target is required'}, 400
        try:
            start = date.fromisoformat(data.get('startDate', ''))
            end = date.fromisoformat(data.get('endDate', ''))
        except (ValueError, TypeError):
            return {'error': 'Valid dates are required'}, 400
        if start > end:
            return {'error': 'End date must be on or after start date'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if method == 'POST':
            challenge = Challenge(business_user_id=user.id, title=title.strip(), target_value=target,
                                  metric_type=metric, start_date=start, end_date=end)
            db.add(challenge)
            db.commit()
            return {'challenge': challenge_payload(challenge)}, 201
        rows = db.query(Challenge).filter_by(business_user_id=user.id).all()
        return {'challenges': [challenge_payload(row) for row in rows]}, 200
    finally:
        db.close()


def business_cohort_ctrl(user_id: str, method: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).with_for_update().one()
        cohort = db.query(Cohort).filter_by(business_user_id=user.id).order_by(Cohort.cohort_id).first()
        if not cohort and method == 'POST':
            cohort = Cohort(business_user_id=user.id, cohort_name='Opt-in activity cohort')
            db.add(cohort)
            db.commit()
        if not cohort:
            return {'cohort': None}, 200
        member_count = db.query(CohortMember).filter_by(cohort_id=cohort.cohort_id).count()
        return {'cohort': {'id': cohort.cohort_id, 'name': cohort.cohort_name, 'memberCount': member_count}}, 200
    finally:
        db.close()


def business_overview_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        cohort = db.query(Cohort).filter_by(business_user_id=user.id).order_by(Cohort.cohort_id).first()
        cohort_members = db.query(CohortMember).filter_by(cohort_id=cohort.cohort_id).count() if cohort else 0
        return {
            'counts': {
                'services': db.query(BusinessService).filter_by(business_user_id=user.id, is_active=True).count(),
                'events': db.query(BusinessEvent).filter_by(business_user_id=user.id).count(),
                'posts': db.query(BusinessPost).filter_by(business_user_id=user.id).count(),
                'products': db.query(Product).filter_by(business_user_id=user.id, is_active=True).count(),
                'challenges': db.query(Challenge).filter_by(business_user_id=user.id).count(),
                'cohortMembers': cohort_members,
            }
        }, 200
    finally:
        db.close()


def _collect_cohort_daily_data(db, user_id: str):
    user = db.query(User).filter_by(user_id=user_id).one()
    cohort = db.query(Cohort).filter_by(business_user_id=user.id).order_by(Cohort.cohort_id).first()
    if not cohort:
        return None, None
    today = date.today()
    cutoff = (today - timedelta(days=29)).isoformat()
    rows = db.query(DailyLog).join(CohortMember, DailyLog.pseudonym_token == CohortMember.pseudonym_token).filter(
        CohortMember.cohort_id == cohort.cohort_id, DailyLog.is_simulated.is_(False),
        DailyLog.date >= cutoff, DailyLog.date <= today.isoformat(),
    ).order_by(DailyLog.log_id).all()
    daily = {}
    for log in rows:
        values = daily.setdefault((log.pseudonym_token, log.date), {})
        if log.steps is not None:
            values['steps'] = log.steps
        if log.sleep is not None:
            values['sleep'] = log.sleep
    return today, daily


def business_analytics_ctrl(user_id: str):
    db = SessionLocal()
    try:
        _, daily = _collect_cohort_daily_data(db, user_id)
        if daily is None:
            return {'error': 'Enable an opt-in cohort first'}, 404
        metrics = {}
        for field in ('steps', 'sleep'):
            by_member = {}
            for (token, _), values in daily.items():
                if field in values:
                    by_member.setdefault(token, []).append(values[field])
            if len(by_member) >= 5:
                averages = [sum(values) / len(values) for values in by_member.values()]
                metrics[field] = {'contributors': len(by_member), 'average': round(sum(averages) / len(averages), 1)}
            else:
                metrics[field] = None
        dates = sorted({log_date for _, log_date in daily})
        trend = []
        for log_date in dates:
            values = [values['steps'] for (_, day), values in daily.items() if day == log_date and 'steps' in values]
            if len(values) >= 5:
                trend.append({'date': log_date, 'contributors': len(values), 'averageSteps': round(sum(values) / len(values), 1)})
        return {
            'metrics': metrics, 'stepsTrend': trend,
            'note': 'Opt-in aggregates only; each displayed value has at least five contributors. Simulated data is excluded. Thresholding alone does not guarantee anonymity.',
        }, 200
    finally:
        db.close()


def business_analytics_export_csv_ctrl(user_id: str):
    db = SessionLocal()
    try:
        today, daily = _collect_cohort_daily_data(db, user_id)
        if daily is None:
            return {'error': 'Enable an opt-in cohort first'}, 404, None
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Cohort Analytics Export', f'Generated: {datetime.now().isoformat()}', 'Non-clinical lifestyle guidance only - Not medical advice'])
        writer.writerow([])
        writer.writerow(['Metric', 'Contributors', 'Average', 'Status'])
        for field in ('steps', 'sleep'):
            by_member = {}
            for (token, _), values in daily.items():
                if field in values:
                    by_member.setdefault(token, []).append(values[field])
            if len(by_member) >= 5:
                averages = [sum(values) / len(values) for values in by_member.values()]
                writer.writerow([field.title(), len(by_member), round(sum(averages) / len(averages), 1), 'Sufficient contributors'])
            else:
                writer.writerow([field.title(), len(by_member), '', 'Suppressed (< 5 contributors)'])
        writer.writerow([])
        writer.writerow(['Date', 'Contributors', 'Average Steps', 'Status'])
        for log_date in sorted({log_date for _, log_date in daily}):
            values = [values['steps'] for (_, day), values in daily.items() if day == log_date and 'steps' in values]
            if len(values) >= 5:
                writer.writerow([log_date, len(values), round(sum(values) / len(values), 1), 'Sufficient contributors'])
            else:
                writer.writerow([log_date, len(values), '', 'Suppressed (< 5 contributors)'])
        return io.BytesIO(output.getvalue().encode('utf-8')), 200, f'cohort_analytics_{today.isoformat()}.csv'
    finally:
        db.close()


def business_analytics_export_pdf_ctrl(user_id: str):
    db = SessionLocal()
    try:
        today, daily = _collect_cohort_daily_data(db, user_id)
        if daily is None:
            return {'error': 'Enable an opt-in cohort first'}, 404, None
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        elements = [
            Paragraph('Healthy360 Cohort Analytics Report', styles['Title']),
            Paragraph(f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', styles['Normal']),
            Paragraph('Non-clinical lifestyle guidance only - Not medical advice', styles['Italic']),
            Spacer(1, 12),
        ]
        metrics_data = [['Metric', 'Contributors', 'Average', 'Status']]
        for field in ('steps', 'sleep'):
            by_member = {}
            for (token, _), values in daily.items():
                if field in values:
                    by_member.setdefault(token, []).append(values[field])
            if len(by_member) >= 5:
                averages = [sum(values) / len(values) for values in by_member.values()]
                metrics_data.append([field.title(), str(len(by_member)), str(round(sum(averages) / len(averages), 1)), 'Sufficient contributors'])
            else:
                metrics_data.append([field.title(), str(len(by_member)), '', 'Suppressed (< 5 contributors)'])
        metrics_table = Table(metrics_data, colWidths=[120, 100, 100, 180])
        metrics_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey), ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10), ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige), ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        elements.extend([Paragraph('Aggregate Metrics (30-day window)', styles['Heading2']), metrics_table, Spacer(1, 12)])

        trend_data = [['Date', 'Contributors', 'Average Steps', 'Status']]
        for log_date in sorted({log_date for _, log_date in daily}):
            values = [values['steps'] for (_, day), values in daily.items() if day == log_date and 'steps' in values]
            if len(values) >= 5:
                trend_data.append([log_date, str(len(values)), str(round(sum(values) / len(values), 1)), 'Sufficient contributors'])
            else:
                trend_data.append([log_date, str(len(values)), '', 'Suppressed (< 5 contributors)'])
        trend_table = Table(trend_data, colWidths=[100, 100, 100, 200])
        trend_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey), ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9), ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige), ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        elements.extend([
            Paragraph('Daily Step Trend (30-day window)', styles['Heading2']), trend_table, Spacer(1, 12),
            Paragraph('Note: Opt-in aggregates only; each displayed value has at least five contributors. Simulated data is excluded. Thresholding alone does not guarantee anonymity.', styles['Italic']),
        ])
        doc.build(elements)
        buffer.seek(0)
        return buffer, 200, f'cohort_analytics_{today.isoformat()}.pdf'
    finally:
        db.close()


def business_products_ctrl(user_id: str, method: str, data=None):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if method == 'POST':
            if not isinstance(data, dict):
                return {'error': 'Product payload must be an object'}, 400
            ptype = data.get('type')
            if ptype not in ('partner_perk', 'partner_program'):
                return {'error': 'type must be partner_perk or partner_program'}, 400
            title = (data.get('title') or '').strip()
            description = (data.get('description') or '').strip()
            if not title or not description:
                return {'error': 'title and description are required'}, 400
            try:
                price_cents = max(0, int(round(float(data.get('price', 0)) * 100)))
            except (TypeError, ValueError):
                return {'error': 'Invalid price'}, 400
            content = {
                'sponsorName': user.name,
                'partnerBadge': 'OFFICIAL PARTNER SPONSOR' if ptype == 'partner_perk' else 'VERIFIED PARTNER PROGRAM',
                'redeemCode': (data.get('redeemCode') or f'H360-{uuid.uuid4().hex[:6].upper()}').strip(),
                'validUntil': (data.get('validUntil') or '2026-12-31').strip(),
                'locations': (data.get('locations') or 'All Partner Outlets').strip(),
                'terms': (data.get('terms') or 'Present voucher code at partner checkout.').strip(),
                'notes': 'Partner offering on Healthy360. Non-clinical wellness support.',
            }
            prod = Product(
                product_code=f'partner_{uuid.uuid4().hex[:12]}', product_type=ptype,
                business_user_id=user.id, sponsor_name=user.name, is_sponsored=(ptype == 'partner_perk'),
                title=title[:200], description=description[:2000], content_json=content,
                price_cents=price_cents, currency='SGD', is_active=True, premium_only=False,
            )
            db.add(prod)
            db.commit()
            return {'item': {
                'id': prod.product_id, 'type': prod.product_type, 'title': prod.title,
                'description': prod.description, 'price': float(prod.price_cents) / 100.0,
                'sponsorName': prod.sponsor_name, 'isSponsored': prod.is_sponsored, 'content': prod.content_json,
            }}, 201
        items = db.query(Product).filter_by(business_user_id=user.id, is_active=True).order_by(Product.product_id.desc()).all()
        return {'items': [{
            'id': p.product_id, 'type': p.product_type, 'title': p.title,
            'description': p.description, 'price': float(p.price_cents) / 100.0,
            'sponsorName': p.sponsor_name, 'isSponsored': p.is_sponsored, 'content': p.content_json,
        } for p in items]}, 200
    finally:
        db.close()


def business_update_product_ctrl(user_id: str, product_id: int, data):
    if not isinstance(data, dict):
        return {'error': 'Product payload must be an object'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        prod = db.query(Product).filter_by(product_id=product_id, business_user_id=user.id, is_active=True).first()
        if not prod:
            return {'error': 'Store item not found'}, 404
        ptype = data.get('type', prod.product_type)
        if ptype not in ('partner_perk', 'partner_program'):
            return {'error': 'type must be partner_perk or partner_program'}, 400
        title = (data.get('title') or '').strip()
        description = (data.get('description') or '').strip()
        if not title or not description:
            return {'error': 'title and description are required'}, 400
        try:
            price_cents = max(0, int(round(float(data.get('price', 0)) * 100)))
        except (TypeError, ValueError):
            return {'error': 'Invalid price'}, 400
        existing_content = dict(prod.content_json or {})
        existing_content.update({
            'sponsorName': user.name,
            'partnerBadge': 'OFFICIAL PARTNER SPONSOR' if ptype == 'partner_perk' else 'VERIFIED PARTNER PROGRAM',
            'redeemCode': (data.get('redeemCode') or existing_content.get('redeemCode') or f'H360-{uuid.uuid4().hex[:6].upper()}').strip(),
            'validUntil': (data.get('validUntil') or existing_content.get('validUntil') or '2026-12-31').strip(),
            'locations': (data.get('locations') or existing_content.get('locations') or 'All Partner Outlets').strip(),
        })
        prod.product_type = ptype
        prod.is_sponsored = (ptype == 'partner_perk')
        prod.title = title[:200]
        prod.description = description[:2000]
        prod.price_cents = price_cents
        prod.content_json = existing_content
        db.commit()
        return {'item': {
            'id': prod.product_id, 'type': prod.product_type, 'title': prod.title,
            'description': prod.description, 'price': float(prod.price_cents) / 100.0,
            'sponsorName': prod.sponsor_name, 'isSponsored': prod.is_sponsored, 'content': prod.content_json,
        }}, 200
    finally:
        db.close()


def business_delete_product_ctrl(user_id: str, product_id: int):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        prod = db.query(Product).filter_by(product_id=product_id, business_user_id=user.id, is_active=True).first()
        if not prod:
            return {'error': 'Store item not found'}, 404
        prod.is_active = False
        db.commit()
        return {'message': 'Store item removed'}, 200
    finally:
        db.close()


def submit_article_ctrl(user_id: str, data):
    if not isinstance(data, dict):
        return {'error': 'Article payload must be an object'}, 400
    title = (data.get('title') or '').strip()
    category = (data.get('category') or 'recovery_pacing').strip()
    summary = (data.get('summary') or '').strip()
    content = (data.get('content') or '').strip()
    author_name = (data.get('authorName') or '').strip()
    author_credentials = (data.get('authorCredentials') or '').strip()
    if not title or not summary or not content or not author_name:
        return {'error': 'Title, authorName, summary, and content are required'}, 400
    if category not in ('sleep_science', 'recovery_pacing', 'nutrition_habits', 'cardio_training'):
        return {'error': 'Invalid category'}, 400
    refs = [str(r).strip() for r in (data.get('references') or []) if isinstance(r, str) and r.strip()]
    try:
        read_time = max(1, min(int(data.get('readTimeMinutes') or 6), 60))
    except (TypeError, ValueError):
        read_time = 6

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        is_admin = user.role == 'admin'
        article = EducationalArticle(
            author_id=user.id, author_name=author_name[:120],
            author_credentials=(author_credentials or 'Verified Health & Exercise Professional')[:200],
            title=title[:200], category=category, summary=summary[:500], content_body=content,
            read_time_minutes=read_time, references_json=refs, is_premium_only=True,
            approval_status='approved' if is_admin and data.get('publishImmediately') else 'pending',
            reviewed_by=user.id if is_admin and data.get('publishImmediately') else None,
            published_at=datetime.now(timezone.utc).replace(tzinfo=None) if is_admin and data.get('publishImmediately') else None,
        )
        db.add(article)
        db.commit()
        return {'article': _article_payload(article)}, 201
    finally:
        db.close()


def marketplace_ctrl(auth_header: str, verify_token_fn):
    db = SessionLocal()
    try:
        user_obj = None
        if auth_header.startswith('Bearer '):
            token_data = verify_token_fn(auth_header.replace('Bearer ', ''))
            if token_data:
                user_obj = db.query(User).filter(User.user_id == token_data.get('sub')).first()
        my_service_ids = {r.service_id for r in db.query(ServiceReservation.service_id).filter_by(user_id=user_obj.id).all()} if user_obj else set()
        my_event_ids = {r.event_id for r in db.query(EventRegistration.event_id).filter_by(user_id=user_obj.id).all()} if user_obj else set()

        result = {}
        for resource, model in BUSINESS_MODELS.items():
            query = db.query(model, User.name).join(User, model.business_user_id == User.id).filter(User.is_active.is_(True))
            if resource == 'services':
                items = []
                for item, name in query.filter(BusinessService.is_active.is_(True)).all():
                    items.append({**business_payload(resource, item), 'business': name, 'is_reserved': item.service_id in my_service_ids})
                result[resource] = items
            elif resource == 'events':
                items = []
                for item, name in query.filter(BusinessEvent.status == 'scheduled', BusinessEvent.event_datetime >= datetime.now()).all():
                    reg_count = db.query(EventRegistration).filter_by(event_id=item.event_id).count()
                    items.append({
                        **business_payload(resource, item), 'business': name,
                        'is_reserved': item.event_id in my_event_ids, 'registered_count': reg_count,
                        'spots_left': max(0, item.capacity - reg_count), 'is_full': reg_count >= item.capacity,
                    })
                result[resource] = items
            else:
                query = query.filter((BusinessPost.expires_at.is_(None)) | (BusinessPost.expires_at >= datetime.now()))
                result[resource] = [{**business_payload(resource, item), 'business': name} for item, name in query.all()]
        return result, 200
    finally:
        db.close()


def reserve_marketplace_ctrl(user_id: str, resource: str, item_id: int):
    if resource not in ('services', 'events'):
        return {'error': 'Unknown resource'}, 404
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if resource == 'services':
            item = db.query(BusinessService).filter_by(service_id=item_id, is_active=True).with_for_update().first()
            if not item:
                return {'error': 'Service not available'}, 404
            reservation = ServiceReservation(service_id=item_id, user_id=user.id)
        else:
            item = db.query(BusinessEvent).filter_by(event_id=item_id, status='scheduled').with_for_update().first()
            if not item or item.event_datetime < datetime.now():
                return {'error': 'Event not available'}, 404
            if db.query(EventRegistration).filter_by(event_id=item_id).count() >= item.capacity:
                return {'error': 'Event is full'}, 409
            reservation = EventRegistration(event_id=item_id, user_id=user.id)
        db.add(reservation)
        db.commit()
        return {'message': 'Reservation recorded'}, 201
    except IntegrityError:
        db.rollback()
        return {'error': 'Already reserved'}, 409
    finally:
        db.close()


def cancel_marketplace_ctrl(user_id: str, resource: str, item_id: int):
    if resource not in ('services', 'events'):
        return {'error': 'Unknown resource'}, 404
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if resource == 'services':
            item = db.query(ServiceReservation).filter_by(service_id=item_id, user_id=user.id).first()
            if not item:
                return {'error': 'No active reservation found for this service'}, 404
            db.delete(item)
        else:
            item = db.query(EventRegistration).filter_by(event_id=item_id, user_id=user.id).first()
            if not item:
                return {'error': 'No active registration found for this event'}, 404
            db.delete(item)
        db.commit()
        return {'message': 'Reservation cancelled successfully'}, 200
    finally:
        db.close()


def event_notifications_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        notices = db.query(EventNotification, BusinessEvent).join(
            BusinessEvent, EventNotification.event_id == BusinessEvent.event_id
        ).filter(EventNotification.user_id == user.id).order_by(EventNotification.notification_id.desc()).all()
        return {'notifications': [
            {'id': notice.notification_id, 'message': notice.message, 'event': business_payload('events', event)}
            for notice, event in notices
        ]}, 200
    finally:
        db.close()


def _resolve_optional_user(db, auth_header: str, verify_token_fn):
    if not auth_header or not verify_token_fn or not auth_header.startswith('Bearer '):
        return None
    token_data = verify_token_fn(auth_header.replace('Bearer ', ''))
    if not token_data:
        return None
    return db.query(User).filter(User.user_id == token_data.get('sub')).first()


def public_challenges_ctrl(auth_header: str = '', verify_token_fn=None):
    db = SessionLocal()
    try:
        user_obj = _resolve_optional_user(db, auth_header, verify_token_fn)
        joined_ids = {
            row.challenge_id
            for row in db.query(ChallengeEntry.challenge_id).filter_by(user_id=user_obj.id).filter(
                ChallengeEntry.participant_token.isnot(None)
            ).all()
        } if user_obj else set()
        rows = db.query(Challenge, User.name).join(User, Challenge.business_user_id == User.id).filter(
            User.is_active.is_(True), Challenge.end_date >= date.today()
        ).all()
        return {'challenges': [
            {**challenge_payload(challenge), 'business': name, 'joined': challenge.challenge_id in joined_ids}
            for challenge, name in rows
        ]}, 200
    finally:
        db.close()


def challenge_participation_ctrl(user_id: str, challenge_id: int, method: str, data=None):
    if method == 'POST' and (not isinstance(data, dict) or data.get('consent') is not True):
        return {'error': 'Explicit consent to a public pseudonymous score is required'}, 400
    db = SessionLocal()
    try:
        challenge = db.query(Challenge).filter_by(challenge_id=challenge_id).first()
        if not challenge or (method == 'POST' and challenge.end_date < date.today()):
            return {'error': 'Challenge is unavailable'}, 404
        user = db.query(User).filter_by(user_id=user_id).one()
        entry = db.query(ChallengeEntry).filter_by(challenge_id=challenge_id, user_id=user.id).first()
        if method == 'DELETE':
            if not entry:
                return {'error': 'Not participating'}, 404
            db.delete(entry)
            db.commit()
            return {'message': 'Participation removed'}, 200
        if entry and entry.participant_token:
            return {'error': 'Already participating'}, 409
        if not entry:
            entry = ChallengeEntry(challenge_id=challenge_id, user_id=user.id)
            db.add(entry)
        entry.participant_token = str(uuid.uuid4())
        points_earned = _award_points(db, user, 50, 'challenge_join', f'Joined challenge: {challenge.title}', f'challenge_join:{challenge_id}')
        db.commit()
        return {'participant': entry.participant_token, 'pointsEarned': points_earned, 'pointsBalance': user.points_balance}, 201
    except IntegrityError:
        db.rollback()
        return {'error': 'Already participating'}, 409
    finally:
        db.close()


def challenge_leaderboard_ctrl(challenge_id: int, auth_header: str, verify_token_fn):
    db = SessionLocal()
    try:
        challenge = db.query(Challenge).filter_by(challenge_id=challenge_id).first()
        if not challenge:
            return {'error': 'Challenge not found'}, 404
        current_user_pk = None
        if auth_header.startswith('Bearer '):
            token_data = verify_token_fn(auth_header.replace('Bearer ', ''))
            if token_data:
                me = db.query(User).filter(User.user_id == token_data.get('sub')).first()
                if me:
                    current_user_pk = me.id

        entries = db.query(ChallengeEntry, UserProfile, User).join(
            UserProfile, UserProfile.user_id == ChallengeEntry.user_id
        ).join(
            User, User.id == UserProfile.user_id
        ).filter(ChallengeEntry.challenge_id == challenge_id, ChallengeEntry.participant_token.isnot(None)).all()

        rows = []
        metric = challenge.metric_type or 'steps'
        for _, profile, u in entries:
            if metric == 'workouts':
                score = db.query(ActivityLog).filter(
                    ActivityLog.pseudonym_token == profile.pseudonym_token,
                    ActivityLog.activity_date >= challenge.start_date, ActivityLog.activity_date <= challenge.end_date,
                ).count()
            elif metric == 'active_minutes':
                acts = db.query(ActivityLog.duration_minutes).filter(
                    ActivityLog.pseudonym_token == profile.pseudonym_token,
                    ActivityLog.activity_date >= challenge.start_date, ActivityLog.activity_date <= challenge.end_date,
                ).all()
                score = sum(int(d or 0) for (d,) in acts)
            elif metric == 'sleep_consistency':
                daily_sleep = db.query(DailyLog.date, func.max(DailyLog.sleep)).filter(
                    DailyLog.pseudonym_token == profile.pseudonym_token, DailyLog.is_simulated.is_(False),
                    DailyLog.date >= challenge.start_date.isoformat(), DailyLog.date <= challenge.end_date.isoformat(),
                    DailyLog.sleep.isnot(None),
                ).group_by(DailyLog.date).all()
                score = sum(1 for _, sl in daily_sleep if sl is not None and float(sl) >= 7.0)
            else:
                daily = db.query(DailyLog.date, func.max(DailyLog.steps)).filter(
                    DailyLog.pseudonym_token == profile.pseudonym_token, DailyLog.is_simulated.is_(False),
                    DailyLog.date >= challenge.start_date.isoformat(), DailyLog.date <= challenge.end_date.isoformat(),
                    DailyLog.steps.isnot(None),
                ).group_by(DailyLog.date).all()
                score = sum(max(0, min(20000, int(steps))) for _, steps in daily)

            if current_user_pk is not None and u.id == current_user_pk and score >= int(challenge.target_value or 1):
                _award_points(db, u, 150, 'challenge_complete', f'Completed challenge: {challenge.title}', f'challenge_complete:{challenge_id}')
                db.commit()

            first_name = (
                u.name.strip().split()[0] if u.name and u.name.strip()
                else (profile.display_name.strip().split()[0] if profile.display_name and profile.display_name.strip() else 'Member')
            )
            rows.append({'participant': first_name, 'score': score, '_uid': u.id})

        note_map = {
            'steps': 'Scores use non-simulated logs, capped at 20,000 steps per day.',
            'workouts': 'Scores count logged workout sessions during the challenge period.',
            'active_minutes': 'Scores sum active workout minutes logged during the challenge period.',
            'sleep_consistency': 'Scores count nights with 7.0+ hours of sleep logged.',
        }
        rows.sort(key=lambda item: (-item['score'], item['participant']))
        current_user_rank = None
        standings = []
        for idx, row in enumerate(rows):
            if current_user_pk is not None and row['_uid'] == current_user_pk:
                current_user_rank = idx + 1
            standings.append({'participant': row['participant'], 'score': row['score']})

        return {
            'challenge': challenge_payload(challenge), 'standings': standings,
            'currentUserRank': current_user_rank, 'note': note_map.get(metric, note_map['steps']),
        }, 200
    finally:
        db.close()


def public_cohorts_ctrl(auth_header: str = '', verify_token_fn=None):
    db = SessionLocal()
    try:
        user_obj = _resolve_optional_user(db, auth_header, verify_token_fn)
        joined_ids = set()
        if user_obj:
            profile = db.query(UserProfile).filter_by(user_id=user_obj.id).first()
            if profile:
                joined_ids = {
                    row.cohort_id
                    for row in db.query(CohortMember.cohort_id).filter_by(pseudonym_token=profile.pseudonym_token).all()
                }
        rows = db.query(Cohort, User.name).join(User, Cohort.business_user_id == User.id).filter(User.is_active.is_(True)).all()
        return {'cohorts': [
            {'id': cohort.cohort_id, 'name': cohort.cohort_name, 'business': name, 'joined': cohort.cohort_id in joined_ids}
            for cohort, name in rows
        ]}, 200
    finally:
        db.close()


def cohort_participation_ctrl(user_id: str, cohort_id: int, method: str, data=None):
    if method == 'POST' and (not isinstance(data, dict) or data.get('consent') is not True):
        return {'error': 'Explicit consent to aggregate sharing is required'}, 400
    db = SessionLocal()
    try:
        cohort = db.query(Cohort).filter_by(cohort_id=cohort_id).first()
        if not cohort:
            return {'error': 'Cohort not found'}, 404
        user = db.query(User).filter_by(user_id=user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        member = db.query(CohortMember).filter_by(cohort_id=cohort_id, pseudonym_token=profile.pseudonym_token).first()
        if method == 'POST':
            if member:
                return {'error': 'Already participating'}, 409
            db.add(CohortMember(cohort_id=cohort_id, pseudonym_token=profile.pseudonym_token))
        else:
            if not member:
                return {'error': 'Not participating'}, 404
            db.delete(member)
        db.add(Consent(
            user_id=user.id, consent_type='cohort_anonymized_sharing', policy_version=f'c{cohort_id}:v1',
            is_granted=(method == 'POST'),
            revoked_at=datetime.now(timezone.utc).replace(tzinfo=None) if method == 'DELETE' else None,
        ))
        db.commit()
        return {'message': 'Participation saved' if method == 'POST' else 'Participation removed'}, 200
    except IntegrityError:
        db.rollback()
        return {'error': 'Already participating'}, 409
    finally:
        db.close()
