-- Where is it in the shop? One row per (category, subcategory).
select distinct
    {{ surrogate_key(['category', 'subcategory']) }} as category_key,
    category,
    subcategory
from {{ ref('curated_products') }}