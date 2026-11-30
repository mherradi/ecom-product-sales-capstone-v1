-- Gemini already did the heavy lifting at collection time (it turned the
-- free-text spec line into ram_gb, storage_gb, brand...). This model's
-- job is the narrow cleanup still worth doing in SQL: parse the price
-- string, defensively re-normalize the enum-like fields, and derive a
-- few features. No staging layer: landing is already one row per product.

select
    id,
    source_url,
    scraped_at,
    last_seen_at,

    category,
    subcategory,

    title,
    description,

    -- "$1,178.99" -> 1178.99
    price,
    safe_cast(regexp_replace(price, r'[^0-9.]', '') as numeric) as price_usd,
    coalesce(currency, 'USD') as currency,

    coalesce(review_count, 0) as review_count,
    -- Gemini counts star icons; anything outside 0-5 is a bad extraction.
    case when rating between 0 and 5 then rating end as rating,

    coalesce(nullif(trim(brand), ''), 'Unknown') as brand,
    screen_size_inches,
    cpu,
    ram_gb,
    storage_gb,
    -- Defensive re-normalization: never trust an upstream "already clean"
    -- field blindly -- if the vocabulary drifts (model upgrade, prompt
    -- tweak), curated's contract still holds.
    case
        when storage_type in ('HDD', 'SSD', 'eMMC') then storage_type
        else 'unknown'
    end as storage_type,
    operating_system,
    color,

    array_length(json_query_array(storage_options)) as storage_option_count,

    -- Reviews are the closest thing to units sold this shop exposes:
    -- price x reviews is a revenue PROXY, not real revenue.
    safe_cast(regexp_replace(price, r'[^0-9.]', '') as numeric) * coalesce(review_count, 0) as revenue_proxy_usd

from {{ source('shop_landing', 'products') }}