-- Singular test: returns rows that break the rule. Passes when empty.
select offer_id, price_usd
from {{ ref('fct_product_offers') }}
where price_usd <= 0