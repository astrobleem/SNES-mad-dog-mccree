# Mad Dog McCree NTSC/PAL MSU-1 build. Pass the disc image or directory.
SOURCE_DISC ?= Mad Dog McCree (USA).zip
export SOURCE_DISC
WORKERS ?= 4
PYTHON ?= python3
WLA := tools/wla-dx-9.5-svn
AS65816 := build/bin/wla-65816
ASSPC := build/bin/wla-spc700
LINK := build/bin/wlalink
ROM := build/MadDogMcCree.sfc
SPCDIR := src/object/audio/spc700
SPCBIN := build/$(SPCDIR)/apucode.bin
SOURCE := $(sort $(wildcard src/core/*.65816 src/*.65816 src/text/*.65816) \
  $(foreach module,audio background brightness default dimension iterator msu1 palette script sort unit_test,$(wildcard src/object/$(module)/*.65816)) \
  $(wildcard src/object/hdma/*.65816 src/object/sprite/abstract.Sprite.65816))
SOURCE := $(filter-out src/object/hdma/logoZoom.65816 src/core/persistency.65816 src/object/background/Background.textlayer.16x16.65816,$(SOURCE))
OBJECTS := $(patsubst %.65816,build/%.o,$(SOURCE))
HEADERS := $(shell find src -type f \( -name '*.h' -o -name '*.inc' -o -name '*.registers' -o -name '*.interface' -o -name '*.inheritance' -o -name '*.opcodes' \))
ASSETS := build/cp-ui/stamp build/cp-resources.stamp build/md-records.bin $(SPCBIN)

# Only the audio object includes sound samples. Keep both versions distinct
# so a public build can never use an object left by the local disc build.
SPC_OBJECT := build/src/object/audio/spcinterface.o
RELEASE_OBJECTS := $(subst $(SPC_OBJECT),build/release/spcinterface.o,$(OBJECTS))

.PHONY: all clean game test release
all: distribution/MadDogMcCree.sfc

build/bin/wla-%: $(WLA)/wla-%
	install -D -m755 $< $@

$(LINK): $(WLA)/wlalink/wlalink
	install -D -m755 $< $@

$(SPCBIN): $(SPCDIR)/apucode.spc700 $(wildcard $(SPCDIR)/*.tbl) $(ASSPC) $(LINK)
	mkdir -p $(@D)
	$(ASSPC) -o $< $(@D)/apucode.spcobj
	printf '%s\n' '[objects]' '$(@D)/apucode.spcobj' > $(@D)/link.lst
	$(LINK) -sb $(@D)/link.lst $@

build/cp-resources.stamp: tools/cp_resources.py
	$(PYTHON) $<
	touch $@

$(SPC_OBJECT): build/cp-sounds.bin

build/cp-sounds.bin: tools/md_sounds.py tools/md_index.py
	$(PYTHON) $< "$$SOURCE_DISC" $@

build/release/sounds.bin: tools/md_sounds.py
	$(PYTHON) $< $@

build/release/spcinterface.o: src/object/audio/spcinterface.65816 build/release/sounds.bin $(HEADERS) $(ASSETS) $(AS65816)
	$(AS65816) -o -DMD_RELEASE=1 $< $@

release: build/release/MadDogMcCree.sfc
	mkdir -p prebuilt
	cp $< prebuilt/MadDogMcCree.sfc

build/release/MadDogMcCree.sfc: $(RELEASE_OBJECTS) $(LINK) makefile
	printf '%s\n' '[objects]' $(RELEASE_OBJECTS) > $(@D)/link.lst
	$(LINK) -dsr $(@D)/link.lst $@

build/cp-ui/stamp: tools/cp_sprites.py
	mkdir -p $(@D)
	$(PYTHON) $< $(@D)
	touch $@

build/md-records.bin: tools/md_compile.py tools/md_routes.py tools/md_index.py tools/md_scenes.py
	mkdir -p build
	$(PYTHON) $< "$$SOURCE_DISC" build

build/%.o: %.65816 $(HEADERS) src/main.script src/none.script $(ASSETS) $(AS65816)
	mkdir -p $(@D)
	$(AS65816) -o $< $@

$(ROM): $(OBJECTS) $(LINK) makefile
	printf '%s\n' '[objects]' $(OBJECTS) > build/link.lst
	$(LINK) -dsr build/link.lst $@

distribution/MadDogMcCree.sfc: $(ROM)
	mkdir -p $(@D)
	cp $< $@
	cp build/campaign.json $(@D)/campaign.json

game: all
	$(PYTHON) tools/build_game.py "$$SOURCE_DISC" --rom $(ROM) --output distribution --test-data --workers $(WORKERS)

test: all
	MADDOG_DISC="$$SOURCE_DISC" $(PYTHON) -m unittest discover -s tests -v

clean:
	rm -rf build
