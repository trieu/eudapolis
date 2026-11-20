# Nginx reverse proxy for Eudapolis

This guide configures Nginx as a same-host reverse proxy for the production
Docker Compose deployment. Nginx terminates HTTPS; the Eudapolis API remains
bound to loopback and is not exposed directly to the internet.

Replace `eudapolis.example.com` with the domain you control in every command
and configuration block below.

## 1. Prerequisites

- An Ubuntu/Debian server with `sudo` access.
- DNS `A` record for the domain pointing to the server's public IPv4 address.
  Add an `AAAA` record only when IPv6 is configured and reachable.
- Ports `80/tcp` and `443/tcp` allowed through the cloud firewall and host
  firewall.
- The Eudapolis Compose stack running on the same host, with
  `API_BIND_HOST=127.0.0.1` and `API_PORT=8686` in `.env.production`.
- `DOMAIN=eudapolis.example.com` and `COOKIE_SECURE=true` in `.env.production`.

The production Compose file passes `DOMAIN` to the API. The admin editor uses
it to display local lesson media as an absolute URL, while the database keeps
same-domain media paths relative.

## 2. Install Nginx and Certbot

```sh
sudo apt update
sudo apt install nginx certbot python3-certbot-nginx
sudo systemctl enable --now nginx
```

If UFW is enabled, allow web traffic:

```sh
sudo ufw allow 'Nginx Full'
sudo ufw status
```

Compose publishes host port `8686` to container port `3000`. Do not open
`8686` publicly; Nginx should be the only public entry point.

## 3. Verify the API is reachable locally

From the server, check that the Compose service is healthy and the published
loopback port responds:

```sh
docker compose --env-file .env.production -f compose.yaml ps
curl --fail http://127.0.0.1:8686/api/config
```

If `API_PORT` is changed, use that host port in the Nginx upstream below.

## 4. Add an HTTP site

Use a dedicated site file so the default Nginx site and unrelated virtual
hosts remain untouched:

```sh
sudo nano /etc/nginx/sites-available/eudapolis
```

For a single-site server that intentionally uses the default virtual host, the
same configuration can instead be placed in:

```sh
sudo nano /etc/nginx/sites-available/default
```

Add this HTTP configuration first. Certbot will use it to obtain a certificate
and configure HTTPS:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name eudapolis.example.com;

    # Lesson uploads are limited to 10 MB by the API. Leave room for
    # multipart/form-data overhead; the application enforces the real limit.
    client_max_body_size 12m;

    location / {
        proxy_pass http://127.0.0.1:8686;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Port $server_port;

        # Image generation may take several minutes with a provider.
        proxy_connect_timeout 15s;
        proxy_send_timeout 600s;
        proxy_read_timeout 600s;
    }
}
```

Save and enable the site:

```sh
sudo ln -s /etc/nginx/sites-available/eudapolis /etc/nginx/sites-enabled/eudapolis
```

If `/etc/nginx/sites-enabled/eudapolis` already exists, do not create a second
link. When using the default site file, it is already enabled.

Check the configuration before reloading:

```sh
sudo nginx -t
sudo systemctl reload nginx
```

Confirm HTTP routing before requesting a certificate:

```sh
curl --head http://eudapolis.example.com/
```

## 5. Obtain and install a TLS certificate

Request a Let's Encrypt certificate and let Certbot configure HTTPS and the
HTTP-to-HTTPS redirect:

```sh
sudo certbot --nginx --redirect -d eudapolis.example.com
```

Follow the prompts with an email address for certificate expiry notices. If
Certbot cannot validate the domain, check DNS propagation, firewall rules, and
that port 80 reaches this server.

Verify the resulting configuration and automatic renewal:

```sh
sudo nginx -t
sudo systemctl reload nginx
sudo certbot renew --dry-run
```

Certbot normally adds TLS directives similar to these to the HTTPS server
block:

```nginx
listen 443 ssl;
listen [::]:443 ssl;
ssl_certificate /etc/letsencrypt/live/eudapolis.example.com/fullchain.pem;
ssl_certificate_key /etc/letsencrypt/live/eudapolis.example.com/privkey.pem;
include /etc/letsencrypt/options-ssl-nginx.conf;
ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
```

Keep the HTTP server block as a redirect after Certbot configures HTTPS. Do not
replace Certbot-managed certificate paths with machine-specific development
certificates.

## 6. Verify production settings

The production `.env.production` values should include:

```dotenv
DOMAIN=eudapolis.example.com
API_BIND_HOST=127.0.0.1
API_PORT=8686
COOKIE_SECURE=true
```

Restart/recreate the API after changing Compose environment values:

```sh
./build_docker.sh --no-build
```

Then verify HTTPS and redirects:

```sh
curl --head http://eudapolis.example.com/
curl --head https://eudapolis.example.com/
```

The HTTP request should redirect to HTTPS, and the HTTPS request should return
the application response. Sign in to `/admin` and confirm local lesson media
URLs use the configured domain.

## 7. Operations

```sh
sudo nginx -t
sudo systemctl reload nginx
sudo systemctl status nginx --no-pager
sudo journalctl -u nginx --since '30 minutes ago' --no-pager
docker compose --env-file .env.production -f compose.yaml logs --tail=100 eudapolis_api
```

Nginx access and error logs are normally under `/var/log/nginx/`. Keep log
rotation enabled and avoid logging credentials or other sensitive request
data.

### 8. Example or production

URL: https://eudapolis.com

```sh
server {
    server_name eudapolis.com;

    # Lesson uploads are limited to 10 MB by the API. Leave room for
    # multipart/form-data overhead; the application enforces the real limit.
    client_max_body_size 10m;

    # Cache generated, simulated, and uploaded JPEG/PNG, MP3, and MP4 assets in the
    # browser. The upstream ETag still allows revalidation after max-age.
    location ~* ^/media-assets/(generated-assets|simulated-assets|uploaded-assets)/.*\.(jpe?g|png|mp3|mp4)$ {
        proxy_pass http://192.168.1.4:8686;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Port $server_port;

        add_header Cache-Control "public, max-age=3600, stale-while-revalidate=86400" always;
    }

    location / {
        proxy_pass http://192.168.1.4:8686;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Port $server_port;

        # Image generation may take several minutes with a provider.
        proxy_connect_timeout 15s;
        proxy_send_timeout 600s;
        proxy_read_timeout 600s;
    }

    listen [::]:443 ssl; # managed by Certbot
    listen 443 ssl; # managed by Certbot
    ssl_certificate /etc/letsencrypt/live/eudapolis.com/fullchain.pem; # managed by Certbot
    ssl_certificate_key /etc/letsencrypt/live/eudapolis.com/privkey.pem; # managed by Certbot
    include /etc/letsencrypt/options-ssl-nginx.conf; # managed by Certbot
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem; # managed by Certbot

}
server {
    if ($host = eudapolis.com) {
        return 301 https://$host$request_uri;
    } # managed by Certbot


    listen 80;
    listen [::]:80;
    server_name eudapolis.com;
    return 404; # managed by Certbot


}

```