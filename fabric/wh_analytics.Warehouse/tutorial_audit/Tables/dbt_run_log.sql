CREATE TABLE [tutorial_audit].[dbt_run_log] (
    [invocation_id]          VARCHAR (64)    NULL,
    [target_name]            VARCHAR (30)    NULL,
    [unique_id]              VARCHAR (300)   NULL,
    [resource_type]          VARCHAR (30)    NULL,
    [node_name]              VARCHAR (200)   NULL,
    [status]                 VARCHAR (20)    NULL,
    [failures]               INT             NULL,
    [message]                VARCHAR (4000)  NULL,
    [execution_time_seconds] DECIMAL (12, 3) NULL,
    [run_started_at]         DATETIME2 (6)   NULL,
    [parent_model]           VARCHAR (200)   NULL,
    [column_name]            VARCHAR (200)   NULL,
    [test_kind]              VARCHAR (100)   NULL,
    [severity]               VARCHAR (10)    NULL,
    [declared_in]            VARCHAR (400)   NULL,
    [description]            VARCHAR (500)   NULL,
    [failures_relation]      VARCHAR (400)   NULL,
    [parent_relation]        VARCHAR (400)   NULL
);


GO