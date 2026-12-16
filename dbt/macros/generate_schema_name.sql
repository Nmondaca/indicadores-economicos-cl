{#
  En prod cada capa va a su propio dataset (staging, intermediate, marts).
  En dev y ci todo queda en el dataset del target, para no ensuciar los de prod.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if target.name == 'prod' and custom_schema_name is not none -%}
        {{ custom_schema_name | trim }}
    {%- else -%}
        {{ target.schema }}
    {%- endif -%}
{%- endmacro %}
