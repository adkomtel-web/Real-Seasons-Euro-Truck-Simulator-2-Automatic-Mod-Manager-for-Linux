#!/bin/sh
# Builds both AppImages (x86_64). Needs: curl, python3, tar. Downloads about 500 MB.
set -e
cd "$(dirname "$0")"
mkdir -p build dist && cd build
[ -x mm/bin/micromamba ] || { mkdir -p mm; curl -fL https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C mm bin/micromamba; }
[ -d env ] || CONDA_OVERRIDE_GLIBC=2.17 ./mm/bin/micromamba create -y -r "$PWD/root" -p "$PWD/env" -c conda-forge python=3.12 pygobject gtk3 adwaita-icon-theme librsvg
# licence texts of the bundled libraries
rm -rf licenses && mkdir licenses
find root/pkgs -type d -path '*/info/licenses' | while read -r p; do
  cp -r "$p" "licenses/$(basename "$(dirname "$(dirname "$p")")")"
done
[ -f runtime ] || curl -fL -o runtime https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64
[ -x appimagetool ] || { curl -fL -o appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage; chmod +x appimagetool; }
for game in ets2 ats; do
  rm -rf AppDir && mkdir -p AppDir/usr
  cp -a env/. AppDir/usr/
  (cd AppDir/usr && rm -rf include conda-meta pkgs man share/man share/doc share/gtk-doc share/info lib/pkgconfig lib/cmake \
     lib/python3.12/test lib/python3.12/idlelib lib/python3.12/tkinter lib/python3.12/ensurepip lib/python3.12/site-packages/pip* \
   && find . -name '*.a' -delete && find . -name __pycache__ -exec rm -rf {} +)
  cp -rL env/share/xkeyboard-config-2 AppDir/usr/share/xkb-bundle
  cp -r licenses AppDir/usr/share/bundled-licenses
  cp -r ../src/$game/app AppDir/app
  cp ../LICENSE.md ../THIRD-PARTY-NOTICES.txt AppDir/app/
  cp ../src/$game/AppRun ../src/$game/real-seasons.desktop ../src/$game/real-seasons.png AppDir/
  chmod +x AppDir/AppRun
  name=$(echo $game | tr a-z A-Z)
  ARCH=x86_64 ./appimagetool --appimage-extract-and-run --no-appstream --runtime-file runtime AppDir ../dist/RealSeasons-$name-x86_64.AppImage
done
python3 -c "import shutil; shutil.make_archive('../dist/THIRD-PARTY-LICENSES','zip','licenses')"
echo "Done. See the dist folder."
