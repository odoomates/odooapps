-- a neutralized copy sends no broadcast of the database it comes from
UPDATE om_whatsapp_broadcast
   SET state = 'paused',
       pause_reason = 'This database is a neutralized copy.'
 WHERE state IN ('scheduled', 'running');
