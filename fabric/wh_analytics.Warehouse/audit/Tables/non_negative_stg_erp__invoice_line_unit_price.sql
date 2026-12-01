CREATE TABLE [audit].[non_negative_stg_erp__invoice_line_unit_price] (
    [invoice_no]        VARCHAR (20)    NULL,
    [invoice_line_no]   INT             NULL,
    [document_type]     VARCHAR (10)    NULL,
    [is_credit]         BIT             NULL,
    [invoice_date]      DATE            NULL,
    [order_no]          VARCHAR (20)    NULL,
    [order_line_no]     INT             NULL,
    [customer_no]       VARCHAR (20)    NULL,
    [item_no]           VARCHAR (20)    NULL,
    [quantity]          INT             NULL,
    [unit_price]        DECIMAL (18, 2) NULL,
    [line_discount_pct] DECIMAL (5, 2)  NULL,
    [line_amount]       DECIMAL (18, 2) NULL,
    [shipment_no]       VARCHAR (20)    NULL,
    [posted_at]         DATETIME2 (6)   NULL,
    [_source_file]      VARCHAR (8000)  NULL,
    [_ingested_at]      DATETIME2 (6)   NULL
);


GO