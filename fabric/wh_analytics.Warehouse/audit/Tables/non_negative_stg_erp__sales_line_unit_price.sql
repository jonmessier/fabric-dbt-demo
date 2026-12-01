CREATE TABLE [audit].[non_negative_stg_erp__sales_line_unit_price] (
    [order_no]          VARCHAR (20)    NULL,
    [order_line_no]     INT             NULL,
    [item_no]           VARCHAR (20)    NULL,
    [quantity]          INT             NULL,
    [unit_of_measure]   VARCHAR (10)    NULL,
    [unit_price]        DECIMAL (18, 2) NULL,
    [line_discount_pct] DECIMAL (5, 2)  NULL,
    [_source_file]      VARCHAR (8000)  NULL,
    [_ingested_at]      DATETIME2 (6)   NULL
);


GO