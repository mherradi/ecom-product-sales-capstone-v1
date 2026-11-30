{% snapshot snap_products %}
{{
    config(
        target_database=env_var('CAPSTONE_PROJECT_ID'),
        target_schema='shop_snapshots',
        unique_key='id',
        strategy='check',
        check_cols=['price_usd', 'rating', 'review_count'],
        invalidate_hard_deletes=True,
    )
}}
select id, title, brand, subcategory, price_usd, rating, review_count, last_seen_at
from {{ ref('curated_products') }}
{% endsnapshot %}