CREATE TABLE [audit].[non_negative_stg_prod__packaging_run_units_packaged] (
    [run_id]              VARCHAR (30)   NULL,
    [batch_id]            VARCHAR (20)   NULL,
    [item_no]             VARCHAR (20)   NULL,
    [run_date]            DATE           NULL,
    [packaging_line]      VARCHAR (20)   NULL,
    [units_packaged]      INT            NULL,
    [packaged_volume_bbl] DECIMAL (9, 2) NULL,
    [operator]            VARCHAR (60)   NULL,
    [recorded_at]         DATETIME2 (6)  NULL,
    [_source_file]        VARCHAR (8000) NULL,
    [_ingested_at]        DATETIME2 (6)  NULL
);


GO