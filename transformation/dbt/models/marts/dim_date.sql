-- When was the product first listed (first seen by the crawler)?
select distinct
    date(scraped_at)                         as date_key,
    extract(year  from date(scraped_at))     as year,
    extract(month from date(scraped_at))     as month,
    format_date('%B', date(scraped_at))      as month_name,
    format_date('%A', date(scraped_at))      as day_name
from {{ ref('curated_products') }}