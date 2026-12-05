# GitHub release and PyPI publication

The workflow accepts an existing version tag such as `v4.0.2` or
`v4.0.2rc1` which resolves to a commit on `main`. Set the packaged version
in that commit to match the tag. Run the workflow from `main`.

1. Prepare the GitHub release for the tag. Run the workflow with
   `attach_to_release=true` to build the wheel and source archive and attach
   them with `SHA256SUMS.txt` after testing.

   The build uses the commit time for the wheel and source archive. It
   builds twice from independent copies of the commit and compares the
   distribution bytes before the installation tests.

   ```bash
   gh workflow run publish-pypi.yml --ref main \
     -f tag=v4.0.2 -f attach_to_release=true
   ```

2. Record the SHA-256 of `SHA256SUMS.txt` from the reviewed build. Run again
   with `verify_release=true` to test the exact published files.

   ```bash
   gh workflow run publish-pypi.yml --ref main \
     -f tag=v4.0.2 -f verify_release=true -f manifest_sha256="$MANIFEST_SHA256"
   ```

3. Use the same tag and recorded checksum with `publish=true` after review.
   The PyPI project must authorize this repository's `publish-pypi.yml` workflow
   as a Trusted Publisher for the GitHub environment `pypi`. The workflow
   compares the PyPI files with the tested GitHub files after upload.

The workflow contains the recorded commit and manifest checksum for
`v4.0.1`, so that version can run with the default tag and checksum.
