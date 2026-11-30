-- Q3: Top 10 products by revenue proxy (price x number of reviews).
select
    p.title,
    b.brand,
    c.subcategory,
    f.price_usd,
    f.review_count,
    f.revenue_proxy_usd
from {{ ref('fct_product_offers') }} f
join {{ ref('dim_product') }}  p using (product_key)
join {{ ref('dim_brand') }}    b using (brand_key)
join {{ ref('dim_category') }} c using (category_key)
order by f.revenue_proxy_usd desc
limit 10