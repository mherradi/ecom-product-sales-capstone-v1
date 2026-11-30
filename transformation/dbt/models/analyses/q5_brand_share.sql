-- Q5: Brand "market share": share of all reviews and of the revenue proxy.
select
    b.brand,
    count(*)                                                                as nb_products,
    sum(f.review_count)                                                     as total_reviews,
    round(100 * sum(f.review_count) / sum(sum(f.review_count)) over (), 1)  as pct_of_reviews,
    round(100 * sum(f.revenue_proxy_usd) / sum(sum(f.revenue_proxy_usd)) over (), 1) as pct_of_revenue_proxy
from {{ ref('fct_product_offers') }} f
join {{ ref('dim_brand') }} b using (brand_key)
group by 1
order by pct_of_revenue_proxy desc