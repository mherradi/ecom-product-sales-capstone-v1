{% macro surrogate_key(columns) -%}
    to_hex(md5(concat(
        {%- for c in columns -%}
        coalesce(cast({{ c }} as string), '_unknown_'){% if not loop.last %}, '|', {% endif %}
        {%- endfor -%}
    )))
{%- endmacro %}