-- Q1: What does each brand charge, per sub-category?
select
    c.subcategory,
    b.brand,
    count(*)                    as nb_products,
    round(avg(f.price_usd), 2)  as avg_price_usd,
    min(f.price_usd)            as min_price_usd,
    max(f.price_usd)            as max_price_usd
from {{ ref('fct_product_offers') }} f
join {{ ref('dim_category') }} c using (category_key)
join {{ ref('dim_brand') }}    b using (brand_key)
group by 1, 2
order by 1, avg_price_usd desc