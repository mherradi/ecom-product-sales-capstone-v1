-- Q4: Laptops -- how does the price move with RAM size and storage type?
select
    p.ram_gb,
    p.storage_type,
    count(*)                    as nb_laptops,
    round(avg(f.price_usd), 2)  as avg_price_usd
from {{ ref('fct_product_offers') }} f
join {{ ref('dim_product') }}  p using (product_key)
join {{ ref('dim_category') }} c using (category_key)
where c.subcategory = 'Laptops' and p.ram_gb is not null
group by 1, 2
order by 1, 2