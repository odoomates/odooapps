# Pull agent image. Build from the module folder:
#   docker build -f tools/Dockerfile -t om-backup-agent .
# Run (agent.conf in /srv/agent, backups kept in /srv/odoo-backups, folder = /backups in agent.conf):
#   docker run -d --name om-backup-agent --restart unless-stopped \
#     -v /srv/agent:/config:ro -v /srv/odoo-backups:/backups om-backup-agent
FROM python:3-alpine
WORKDIR /agent
COPY tools/om_backup_agent.py lib/retention.py /agent/
RUN adduser -D -H agent
USER agent
ENTRYPOINT ["python3", "/agent/om_backup_agent.py", "--config", "/config/agent.conf"]
CMD ["--every", "3600"]
