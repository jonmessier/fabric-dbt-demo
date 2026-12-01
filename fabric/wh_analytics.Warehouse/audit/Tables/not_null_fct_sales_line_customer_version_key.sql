CREATE TABLE [audit].[not_null_fct_sales_line_customer_version_key] (
    [sales_line_key]       VARCHAR (80)    NULL,
    [source_system]        VARCHAR (10)    NULL,
    [document_no]          VARCHAR (30)    NULL,
    [document_line_no]     INT             NULL,
    [date_key]             INT             NULL,
    [sale_date]            DATE            NULL,
    [customer_version_key] VARCHAR (64)    NULL,
    [customer_no]          VARCHAR (20)    NULL,
    [product_key]          VARCHAR (40)    NULL,
    [brand_code]           VARCHAR (10)    NULL,
    [channel]              VARCHAR (40)    NULL,
    [state_code]           VARCHAR (2)     NULL,
    [is_credit]            BIT             NULL,
    [quantity]             INT             NULL,
    [net_amount]           DECIMAL (18, 2) NULL,
    [barrels]              DECIMAL (18, 4) NULL,
    [case_equivalents]     DECIMAL (18, 4) NULL,
    [cost_amount]          DECIMAL (18, 2) NULL,
    [gross_margin_amount]  DECIMAL (18, 2) NULL,
    [_ingested_at]         DATETIME2 (6)   NULL
);


GO