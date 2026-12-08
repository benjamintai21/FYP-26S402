"""CLI entrypoint delegating demo seeding to controls.seed_control."""
from controls.seed_control import (
    ADMIN, BUSINESS, DEMO_PASSWORD, LOG_DAYS, MEMBERS, clamp, days_ago, iso_today,
    main, make_log_value, seed_admin, seed_articles, seed_business,
    seed_business_content, seed_feedback, seed_governance_and_logs, seed_member,
    seed_subscription,
)

__all__ = [
    'ADMIN', 'BUSINESS', 'DEMO_PASSWORD', 'LOG_DAYS', 'MEMBERS', 'clamp', 'days_ago', 'iso_today',
    'main', 'make_log_value', 'seed_admin', 'seed_articles', 'seed_business',
    'seed_business_content', 'seed_feedback', 'seed_governance_and_logs', 'seed_member',
    'seed_subscription',
]

if __name__ == "__main__":
    main()
