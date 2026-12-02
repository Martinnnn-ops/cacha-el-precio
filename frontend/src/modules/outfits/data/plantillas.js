// Outfits prehechos, en las dos formas.
//
// AUTOMÁTICAS: dicen qué categoría va en cada parte y la app mete la prenda
// más barata disponible. Se mantienen al día solas — si mañana entra una polera
// más barata, el outfit la usa sin que nadie toque nada.
//
// FIJAS: prendas concretas por id, para destacar una combinación elegida a
// mano. Si una prenda deja de existir, esa ranura se marca como no disponible
// en vez de romper el outfit entero.

export const AUTOMATICAS = [
  {
    id: 'economico',
    nombre: 'Lo más barato',
    descripcion: 'Vestir completo pagando lo mínimo, sea de la tienda que sea.',
    // null = cualquier categoría de esa parte. Sin ropa interior: en una
    // tarjeta de outfit, un calzón como «lo más barato» confundía más que ayudaba.
    porParte: {
      'torso-base': null,
      'torso-abrigo': null,
      piernas: null,
      calcetines: null,
      calzado: null,
    },
  },
  {
    id: 'oficina',
    nombre: 'Para la oficina',
    descripcion: 'Camisa, pantalón y zapatos. Sobrio y sin gastar de más.',
    // Que ninguna ranura se llene con algo que no pega: estilo formal (filtra la
    // prenda por su estilo) y, además, excluir deportivo por palabra clave.
    estilo: 'formal',
    excluir: ['buzo', 'jogger', 'deportivo', 'deportiva', 'training', 'running', 'polar'],
    porParte: {
      'torso-base': ['Camisas'],
      piernas: ['Pantalones'],
      calzado: ['Zapatos'],
    },
  },
  {
    id: 'finde',
    nombre: 'Fin de semana',
    descripcion: 'Polera, jeans y zapatillas. El uniforme de no hacer nada.',
    estilo: 'casual',
    porParte: {
      cabeza: ['Jockeys', 'Gorros'],
      'torso-base': ['Poleras'],
      piernas: ['Pantalones'],
      calzado: ['Zapatillas'],
    },
  },
  {
    id: 'frio',
    nombre: 'Para el frío',
    descripcion: 'Abrigo, gorro y calzado cerrado para los días malos.',
    porParte: {
      cabeza: ['Gorros'],
      'torso-abrigo': ['Abrigos', 'Chaquetas'],
      piernas: ['Pantalones'],
      calzado: ['Zapatos', 'Zapatillas'],
    },
  },
]

// Combinaciones elegidas a mano, por id del catálogo. Vacía desde el 01-12:
// la que había apuntaba a cuatro poleras y ponía una polera en la cabeza, las
// piernas y los pies. Los ids cambian si el catálogo se reagrupa, así que una
// nueva hay que revisarla contra la base del momento.
export const FIJAS = []
