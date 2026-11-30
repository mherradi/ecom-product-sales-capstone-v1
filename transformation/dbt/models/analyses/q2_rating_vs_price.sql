-- Q2: Are better-rated products more expensive?
select
    f.rating,
    count(*)                       as nb_products,
    round(avg(f.price_usd), 2)     as avg_price_usd,
    round(avg(f.review_count), 1)  as avg_reviews
from {{ ref('fct_product_offers') }} f
group by 1
order by 1