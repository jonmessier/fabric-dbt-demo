CREATE TABLE [audit].[not_null_stg_pos__line_item_transaction_id] (
    [transaction_id]  VARCHAR (30)    NULL,
    [line_id]         INT             NULL,
    [item_code]       VARCHAR (30)    NULL,
    [item_name]       VARCHAR (80)    NULL,
    [sales_category]  VARCHAR (20)    NULL,
    [variation]       VARCHAR (20)    NULL,
    [brand_code]      VARCHAR (10)    NULL,
    [package_code]    VARCHAR (20)    NULL,
    [quantity]        INT             NULL,
    [unit_price]      DECIMAL (18, 2) NULL,
    [discount_amount] DECIMAL (18, 2) NULL,
    [line_amount]     DECIMAL (18, 2) NULL,
    [_source_file]    VARCHAR (8000)  NULL,
    [_ingested_at]    DATETIME2 (6)   NULL
);


GO