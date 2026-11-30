-- What is it? One row per product, with every descriptive spec.
-- product_key = the landing UUID (already stable across re-crawls).
select
    id as product_key,
    title,
    description,
    screen_size_inches,
    cpu,
    ram_gb,
    storage_gb,
    storage_type,
    operating_system,
    coalesce(color, 'n/a') as color,
    storage_option_count,
    source_url
from {{ ref('curated_products') }}