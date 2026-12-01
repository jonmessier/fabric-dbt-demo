CREATE TABLE [audit].[not_null_int_order_price_vs_list_invoice_line_key] (
    [invoice_line_key]      VARCHAR (40)    NULL,
    [invoice_no]            VARCHAR (20)    NULL,
    [invoice_line_no]       INT             NULL,
    [invoice_date]          DATE            NULL,
    [order_no]              VARCHAR (20)    NULL,
    [order_date]            DATE            NULL,
    [customer_no]           VARCHAR (20)    NULL,
    [customer_version_key]  VARCHAR (32)    NULL,
    [price_tier]            VARCHAR (5)     NULL,
    [item_no]               VARCHAR (20)    NULL,
    [quantity]              INT             NULL,
    [invoiced_unit_price]   DECIMAL (18, 2) NULL,
    [line_discount_pct]     DECIMAL (5, 2)  NULL,
    [net_amount]            DECIMAL (18, 2) NULL,
    [list_price]            DECIMAL (18, 2) NULL,
    [list_amount]           DECIMAL (18, 2) NULL,
    [price_variance_amount] DECIMAL (18, 2) NULL,
    [price_realization_pct] DECIMAL (9, 4)  NULL
);


GO