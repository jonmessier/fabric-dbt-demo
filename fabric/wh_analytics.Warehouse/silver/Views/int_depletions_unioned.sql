create view [silver].[int_depletions_unioned] as -- The three distributor reports, already in one shape from staging, stacked together.

with northland as (

    select * from [wh_analytics].[silver].[stg_dist__depletion_northland]

),

badger as (

    select * from [wh_analytics].[silver].[stg_dist__depletion_badger]

),

hawkeye as (

    select * from [wh_analytics].[silver].[stg_dist__depletion_hawkeye]

),

unioned as (

    
    select
        distributor_code,
        report_month,
        distributor_account_id,
        account_name,
        city,
        state_code,
        premise_type,
        distributor_sku,
        product_description,
        quantity,
        unit_type,
        _source_file,
        _ingested_at
    from northland
    union all
    
    select
        distributor_code,
        report_month,
        distributor_account_id,
        account_name,
        city,
        state_code,
        premise_type,
        distributor_sku,
        product_description,
        quantity,
        unit_type,
        _source_file,
        _ingested_at
    from badger
    union all
    
    select
        distributor_code,
        report_month,
        distributor_account_id,
        account_name,
        city,
        state_code,
        premise_type,
        distributor_sku,
        product_description,
        quantity,
        unit_type,
        _source_file,
        _ingested_at
    from hawkeye
    
    

)

select * from unioned;

GO