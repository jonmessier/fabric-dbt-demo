CREATE TABLE [audit].[not_null_stg_erp__shipment_shipment_no] (
    [shipment_no]  VARCHAR (20)   NULL,
    [order_no]     VARCHAR (20)   NULL,
    [customer_no]  VARCHAR (20)   NULL,
    [ship_date]    DATE           NULL,
    [ship_from]    VARCHAR (30)   NULL,
    [carrier]      VARCHAR (40)   NULL,
    [posted_at]    DATETIME2 (6)  NULL,
    [_source_file] VARCHAR (8000) NULL,
    [_ingested_at] DATETIME2 (6)  NULL
);


GO