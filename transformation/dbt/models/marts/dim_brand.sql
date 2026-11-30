-- Who makes it? One row per brand.
select distinct
    {{ surrogate_key(['brand']) }} as brand_key,
    brand
from {{ ref('curated_products') }}