-- a neutralized copy writes to no customer: the secrets of the Meta accounts are dropped,
-- and the accounts are to connect again
UPDATE om_social_account
   SET meta_access_token_encrypted = NULL,
       meta_app_secret_encrypted = NULL,
       meta_pin_encrypted = NULL,
       meta_verify_token_encrypted = NULL,
       meta_state = 'draft',
       meta_status_message = NULL
 WHERE provider = 'meta';

-- what was typed in the connection assistant
UPDATE om_whatsapp_meta_setup
   SET access_token_encrypted = NULL,
       app_secret_encrypted = NULL;
