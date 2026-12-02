<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'

import { useComparadorStore } from '@/modules/comparador/store/comparador.store'
import OutfitCard from '@/modules/outfits/components/OutfitCard.vue'
import { AUTOMATICAS, FIJAS } from '@/modules/outfits/data/plantillas'
import { useOutfitStore } from '@/modules/outfits/store/outfit.store'
import AdSlot from '@/shared/components/AdSlot.vue'
import AvisoDatos from '@/shared/components/AvisoDatos.vue'
import BaseButton from '@/shared/components/BaseButton.vue'
import BaseSkeleton from '@/shared/components/BaseSkeleton.vue'

const router = useRouter()
const catalogo = useComparadorStore()
const outfit = useOutfitStore()

const { cargando, error, actualizadoEn, datosDesactualizados, productos } =
  storeToRefs(catalogo)

const BLOQUE_LISTADO = import.meta.env.VITE_ADSENSE_SLOT_LISTADO ?? ''

// Un outfit es para alguien: sin esto se mezclaban prendas de mujer y de
// hombre en la misma tarjeta. Al usarlo, el perchero queda en el mismo género.
const GENEROS = ['Mujer', 'Hombre']
const genero = ref(outfit.genero === 'Hombre' ? 'Hombre' : 'Mujer')

function usar(prendas) {
  outfit.genero = genero.value
  outfit.ponerOutfit(prendas)
  router.push({ name: 'armar' })
}

onMounted(() => catalogo.cargarProductos())
</script>

<template>
  <div class="galeria">
    <AvisoDatos
      :error="error"
      :desactualizado="datosDesactualizados"
      :actualizado-en="actualizadoEn"
      :reintentando="cargando"
      @reintentar="catalogo.cargarProductos({ forzar: true })"
    />

    <header class="galeria__cabecera">
      <h1 class="display galeria__titulo">Outfits listos</h1>

      <p class="galeria__bajada">
        Conjuntos ya armados con las prendas más baratas de cada tipo. Úsalos
        tal cual o cámbiales lo que quieras.
      </p>

      <BaseButton variante="secundario" :to="{ name: 'armar' }">
        Prefiero armarlo yo
      </BaseButton>
    </header>

    <div v-if="cargando && productos.length === 0" class="rejilla">
      <BaseSkeleton v-for="n in 4" :key="n" :alto="300" radio="var(--cep-r-xs)" />
    </div>

    <template v-else>
      <section class="seccion">
        <div class="seccion__cabecera">
          <div>
            <h2 class="seccion-titulo">Se arman solos</h2>
            <p class="mono muted seccion__nota">
              Usan la prenda más barata de cada tipo, así que cambian cuando
              cambian los precios.
            </p>
          </div>
          <div class="segmentado" role="radiogroup" aria-label="Para quién">
            <button v-for="g in GENEROS" :key="g" type="button" role="radio" :aria-checked="genero === g"
              @click="genero = g">{{ g }}</button>
          </div>
        </div>

        <div class="rejilla">
          <OutfitCard
            v-for="plantilla in AUTOMATICAS"
            :key="plantilla.id"
            :plantilla="plantilla"
            :genero="genero"
            @usar="usar"
          />
        </div>
      </section>

      <AdSlot :bloque="BLOQUE_LISTADO" :alto="96" class="galeria__anuncio" />

      <section v-if="FIJAS.length > 0" class="seccion">
        <h2 class="seccion-titulo">Combinaciones elegidas</h2>

        <div class="rejilla">
          <OutfitCard
            v-for="plantilla in FIJAS"
            :key="plantilla.id"
            :plantilla="plantilla"
            @usar="usar"
          />
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.galeria {
  display: flex;
  flex-direction: column;
  gap: var(--cep-sp-8);
}
.galeria__cabecera {
  max-width: 56ch;
}
.galeria__titulo {
  margin: 0 0 var(--cep-sp-2);
  font-size: var(--cep-fs-2xl);
}
.galeria__bajada {
  margin: 0 0 var(--cep-sp-4);
  color: var(--cep-muted);
}
.seccion__cabecera {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--cep-sp-3);
  margin-bottom: var(--cep-sp-4);
}
.seccion__cabecera .seccion__nota {
  margin: 0;
}
.segmentado { display: inline-flex; border: 1px solid var(--cep-line-media); border-radius: var(--cep-r-pill); overflow: hidden; }
.segmentado button {
  font: inherit; font-size: var(--cep-fs-sm); padding: var(--cep-sp-1) var(--cep-sp-4); min-height: 2rem;
  border: 0; background: var(--cep-surface); color: var(--cep-muted); cursor: pointer;
}
.segmentado button + button { border-left: 1px solid var(--cep-line); }
.segmentado button[aria-checked='true'] { background: var(--cep-wash, var(--cep-sunken)); color: var(--cep-ink); font-weight: 600; }
.seccion__nota {
  margin: 0 0 var(--cep-sp-4);
  font-size: var(--cep-fs-xs);
}
.galeria__anuncio {
  margin-block: var(--cep-sp-2);
}
.rejilla {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--cep-sp-4);
}
@media (min-width: 620px) {
  .rejilla {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (min-width: 1024px) {
  .rejilla {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}
</style>
