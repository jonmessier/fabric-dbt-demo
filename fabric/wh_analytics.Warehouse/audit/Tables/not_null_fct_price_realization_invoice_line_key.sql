CREATE TABLE [audit].[not_null_fct_price_realization_invoice_line_key] (
    [invoice_line_key]      VARCHAR (40)    NULL,
    [order_date_key]        INT             NULL,
    [order_date]            DATE            NULL,
    [invoice_date]          DATE            NULL,
    [order_no]              VARCHAR (20)    NULL,
    [customer_version_key]  VARCHAR (64)    NULL,
    [customer_no]           VARCHAR (20)    NULL,
    [product_key]           VARCHAR (40)    NULL,
    [price_tier]            VARCHAR (5)     NULL,
    [quantity]              INT             NULL,
    [list_price]            DECIMAL (18, 2) NULL,
    [invoiced_unit_price]   DECIMAL (18, 2) NULL,
    [line_discount_pct]     DECIMAL (5, 2)  NULL,
    [net_amount]            DECIMAL (18, 2) NULL,
    [list_amount]           DECIMAL (18, 2) NULL,
    [price_variance_amount] DECIMAL (18, 2) NULL,
    [price_realization_pct] DECIMAL (9, 4)  NULL
);


GO