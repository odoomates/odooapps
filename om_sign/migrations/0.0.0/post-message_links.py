def migrate(cr, version):
    """ The messages keep the link that asks to log in, instead of the secret link of the signer. """
    cr.execute(r"""
        UPDATE mail_message
           SET body = regexp_replace(body, '/sign/([0-9]+)/[0-9a-f]{32}', '/sign/open/\1', 'g')
         WHERE model = 'sign.request'
           AND message_type = 'user_notification'
           AND body ~ '/sign/[0-9]+/[0-9a-f]{32}'
    """)
