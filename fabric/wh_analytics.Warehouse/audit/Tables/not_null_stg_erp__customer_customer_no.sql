CREATE TABLE [audit].[not_null_stg_erp__customer_customer_no] (
    [customer_no]   VARCHAR (20)   NULL,
    [customer_name] VARCHAR (120)  NULL,
    [customer_type] VARCHAR (20)   NULL,
    [address_line1] VARCHAR (120)  NULL,
    [city]          VARCHAR (60)   NULL,
    [state_raw]     VARCHAR (40)   NULL,
    [state_text]    VARCHAR (40)   NULL,
    [postal_code]   VARCHAR (10)   NULL,
    [price_tier]    VARCHAR (5)    NULL,
    [territory]     VARCHAR (30)   NULL,
    [salesperson]   VARCHAR (60)   NULL,
    [payment_terms] VARCHAR (20)   NULL,
    [created_date]  DATE           NULL,
    [updated_at]    DATETIME2 (6)  NULL,
    [_source_file]  VARCHAR (8000) NULL,
    [_ingested_at]  DATETIME2 (6)  NULL
);


GO