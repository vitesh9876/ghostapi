# GhostAPI Studio

GhostAPI Studio provides live search through the documented GitHub, Wikipedia,
and Google Books APIs. Configure a title and query, preview results, then download
an independent Flask application and IAM-authenticated AWS SAM package.

## Run locally

```sh
python -m pip install -r requirements.txt
python app.py
python -m pytest -q
```

Open http://127.0.0.1:8000. A local process generates a temporary session signing
key. The Vercel build generates a private signing key per deployment. Set a
private `GHOSTAPI_SESSION_SECRET` to keep sessions across deployments or when
running multiple workers on a different host. The portal
contains only a demo identity, and its displayed test OTP exercises the flow
without an email or SMS service. Google Books can use an optional
`GOOGLE_BOOKS_API_KEY` environment variable for upstream quota.

## Demo

1. From Studio, choose a provider and run its prefilled search. Live results
   are labeled **Live**. **Show sample** provides a separate offline preview.
2. Change the application name and query and download the ZIP. Extract it,
   install its requirements, and run its `app.py` in a separate process after
   stopping Studio. The configured query appears in the generated form.
3. From HAR Inspector, load the example or import a sanitized HAR exported from
   Chrome DevTools. The Inspector processes the file locally and recognizes
   supported GET requests by their documented endpoint. GhostCapture is also
   available as an unpacked extension under `extension/`.
4. From Auth Demo, request a code, enter the displayed test OTP, view the profile,
   and sign out. The demo uses a same-origin cookie and CSRF token. It is a
   synthetic playground and does not grant access to any external system.
5. The exported package README covers SAM validation, build, and deployment.
   The Lambda handler supports API Gateway REST requests with query parameter `q`.
