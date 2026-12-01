CREATE TABLE [audit].[non_negative_stg_pos__transaction_total_amount] (
    [transaction_id]     VARCHAR (30)    NULL,
    [transaction_at]     DATETIME2 (6)   NULL,
    [transaction_date]   DATE            NULL,
    [location]           VARCHAR (20)    NULL,
    [register_id]        VARCHAR (10)    NULL,
    [employee]           VARCHAR (60)    NULL,
    [transaction_status] VARCHAR (20)    NULL,
    [payment_type]       VARCHAR (20)    NULL,
    [customer_program]   VARCHAR (20)    NULL,
    [subtotal_amount]    DECIMAL (18, 2) NULL,
    [tax_amount]         DECIMAL (18, 2) NULL,
    [tip_amount]         DECIMAL (18, 2) NULL,
    [total_amount]       DECIMAL (18, 2) NULL,
    [_source_file]       VARCHAR (8000)  NULL,
    [_ingested_at]       DATETIME2 (6)   NULL
);


GO