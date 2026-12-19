#!/bin/bash

# Rebuild shinx's plugin cache.
# Use from root of shinx source checkout
# Invocation: 
#  $ tools/rebuild_plugin_cache.sh
# This script will alter timestamps of files in your shinx source,
# and will overwrite the main copy of your shinx plugin cache.

# abort on any failure
set -e

if [[ "$OSTYPE" != "linux-gnu"* ]]; then
    echo "This script should be run under GNU Linux only"
    exit 1
fi

echo "`date` Removing user plugin cache"
rm $HOME/.cache/shinx/resources/plugin_cache.json

echo "`date` Refreshing access & update times across shinx source dir"
export TZ_SHINX_BAK=$TZ
export TZ=UTC
git ls-files shinx/ -z | xargs -0 -I{} -- git log -1 --date=iso-local --format="%ad {}" {} | while read -r udate utime utz ufile ; do
  touch -d "$udate $utime" $ufile
done

echo "`date` Post-dating core plugin cache"
touch -d "2024-07-01" shinx/resources/plugin_cache.json

echo "`date` Rebuilding user plugin cache"
python -m shinx --list_probes > /dev/null

echo "`date` Copying user plugin cache over core plugin cache"
cp $HOME/.cache/shinx/resources/plugin_cache.json shinx/resources/
export TZ=$TZ_SHINX_BAK

echo "`date` Done"
