CREATE TABLE [audit].[not_null_snap_erp_customer_customer_no] (
    [customer_no]    VARCHAR (20)  NULL,
    [customer_name]  VARCHAR (120) NULL,
    [customer_type]  VARCHAR (20)  NULL,
    [address_line1]  VARCHAR (120) NULL,
    [city]           VARCHAR (60)  NULL,
    [state_text]     VARCHAR (40)  NULL,
    [postal_code]    VARCHAR (10)  NULL,
    [price_tier]     VARCHAR (5)   NULL,
    [territory]      VARCHAR (30)  NULL,
    [salesperson]    VARCHAR (60)  NULL,
    [payment_terms]  VARCHAR (20)  NULL,
    [updated_at]     DATETIME2 (6) NULL,
    [dbt_scd_id]     VARCHAR (32)  NULL,
    [dbt_updated_at] DATETIME2 (6) NULL,
    [dbt_valid_from] DATETIME2 (6) NULL,
    [dbt_valid_to]   DATETIME2 (6) NULL
);


GO