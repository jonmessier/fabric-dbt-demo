CREATE TABLE [audit].[not_null_int_sales_lines_unioned_sales_line_key] (
    [sales_line_key]       VARCHAR (80)    NULL,
    [source_system]        VARCHAR (10)    NULL,
    [document_no]          VARCHAR (30)    NULL,
    [document_line_no]     INT             NULL,
    [sale_date]            DATE            NULL,
    [order_no]             VARCHAR (20)    NULL,
    [customer_no]          VARCHAR (20)    NULL,
    [customer_type]        VARCHAR (20)    NULL,
    [state_code]           VARCHAR (2)     NULL,
    [item_no]              VARCHAR (20)    NULL,
    [product_code]         VARCHAR (40)    NULL,
    [product_name]         VARCHAR (160)   NULL,
    [brand_code]           VARCHAR (10)    NULL,
    [package_code]         VARCHAR (20)    NULL,
    [is_credit]            BIT             NULL,
    [quantity]             INT             NULL,
    [net_amount]           DECIMAL (18, 2) NULL,
    [barrels]              DECIMAL (18, 4) NULL,
    [case_equivalents]     DECIMAL (18, 4) NULL,
    [standard_cost_amount] DECIMAL (18, 2) NULL,
    [_ingested_at]         DATETIME2 (6)   NULL,
    [channel]              VARCHAR (40)    NULL,
    [channel_group]        VARCHAR (40)    NULL
);


GO