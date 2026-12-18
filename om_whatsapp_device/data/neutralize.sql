-- a neutralized copy writes to no customer: it loses the secret of the WhatsApp Bridge and
-- does not start the bridge, and its accounts get sessions of their own, to link again
DELETE FROM ir_config_parameter
 WHERE key IN ('om_whatsapp_device.secret', 'om_whatsapp_device.autostart');

UPDATE om_social_account
   SET device_key = replace(gen_random_uuid()::text, '-', ''),
       device_state = 'draft',
       device_reason = NULL
 WHERE provider = 'device';
