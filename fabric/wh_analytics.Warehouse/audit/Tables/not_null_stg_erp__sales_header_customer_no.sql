CREATE TABLE [audit].[not_null_stg_erp__sales_header_customer_no] (
    [order_no]            VARCHAR (20)   NULL,
    [customer_no]         VARCHAR (20)   NULL,
    [order_date]          DATE           NULL,
    [requested_ship_date] DATE           NULL,
    [order_status]        VARCHAR (20)   NULL,
    [order_source]        VARCHAR (20)   NULL,
    [updated_at]          DATETIME2 (6)  NULL,
    [_source_file]        VARCHAR (8000) NULL,
    [_ingested_at]        DATETIME2 (6)  NULL
);


GO