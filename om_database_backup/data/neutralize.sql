-- switch off the backups: no scheduled run, no Back Up Now, no restore test, no webhook,
-- and drop the encryption passphrase of the production backups
UPDATE om_backup_config
   SET active = false,
       run_requested = false,
       restore_test_requested = false,
       passphrase_enc = NULL,
       webhook_url = NULL,
       webhook_secret_enc = NULL;

-- archive the destinations and drop their stored passwords, keys and tokens: a neutralized
-- database is copied around, and it must not hold keys to the production backup storage
UPDATE om_backup_destination
   SET active = false,
       secrets_enc = NULL,
       oauth_state_hash = NULL,
       oauth_state_expiry = NULL,
       gdrive_state_hash = NULL,
       gdrive_state_expiry = NULL;

-- revoke every pull agent token and archive the agents
UPDATE om_backup_agent
   SET active = false,
       token_hash = NULL,
       token_hint = NULL,
       token_date = NULL;
