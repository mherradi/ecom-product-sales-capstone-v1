-- Grain: one row per product offer (product currently on sale in the shop).
-- Foreign keys point to the 4 dimensions, the rest are measures.
select
    {{ surrogate_key(['id']) }} as offer_id,

    id as product_key,
    {{ surrogate_key(['brand']) }} as brand_key,
    {{ surrogate_key(['category', 'subcategory']) }} as category_key,
    date(scraped_at) as date_key,

    -- measures
    price_usd,
    review_count,
    rating,
    revenue_proxy_usd,
    safe_divide(price_usd, ram_gb)     as price_per_gb_ram,
    safe_divide(price_usd, storage_gb) as price_per_gb_storage
from {{ ref('curated_products') }}