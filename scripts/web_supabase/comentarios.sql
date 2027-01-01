-- Web de Asuka: comentarios y dedicatorias (29/12/2026). Pegar entero en Supabase → SQL Editor → Run.
-- Quien visita solo puede ESCRIBIR mensajes «pendiente» y LEER los «publicado». Aprobar o borrar solo lo hace
-- Athena con la clave secreta (que nunca va en la web).

create table if not exists public.comentarios (
  id      bigint generated always as identity primary key,
  creado  timestamptz not null default now(),
  cancion text check (cancion is null or char_length(cancion) <= 80),
  tipo    text not null default 'comentario' check (tipo in ('comentario', 'dedicatoria')),
  nombre  text not null check (char_length(btrim(nombre)) between 2 and 40),
  para    text check (para is null or char_length(para) <= 40),
  texto   text not null check (char_length(btrim(texto)) between 3 and 500),
  estado  text not null default 'pendiente' check (estado in ('pendiente', 'publicado', 'rechazado')),
  motivo  text
);
create index if not exists comentarios_estado_cancion on public.comentarios (estado, cancion, creado desc);

alter table public.comentarios enable row level security;
revoke all on public.comentarios from anon, authenticated;
grant select (id, creado, cancion, tipo, nombre, para, texto, estado) on public.comentarios to anon;  -- estado: para filtrar; RLS solo deja ver «publicado»
grant insert (cancion, tipo, nombre, para, texto) on public.comentarios to anon;
-- 01/01/2027: los proyectos nuevos de Supabase ya no dan permisos solos a las tablas nuevas; se dan aquí.
grant usage on schema public to anon, service_role;
grant select, insert, update, delete on public.comentarios to service_role;

drop policy if exists "leer publicados" on public.comentarios;
create policy "leer publicados" on public.comentarios for select to anon using (estado = 'publicado');
drop policy if exists "escribir pendientes" on public.comentarios;
create policy "escribir pendientes" on public.comentarios for insert to anon
  with check (estado = 'pendiente' and motivo is null);

-- freno contra avalanchas: como mucho 30 mensajes nuevos por minuto en total y nada de repetir el mismo texto
create or replace function public.comentarios_freno() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from public.comentarios where creado > now() - interval '1 minute') >= 30 then
    raise exception 'demasiados mensajes, prueba en un minuto';
  end if;
  if exists (select 1 from public.comentarios where texto = new.texto and creado > now() - interval '1 day') then
    raise exception 'mensaje repetido';
  end if;
  new.estado := 'pendiente';
  new.motivo := null;
  return new;
end $$;
drop trigger if exists comentarios_freno on public.comentarios;
create trigger comentarios_freno before insert on public.comentarios
  for each row execute function public.comentarios_freno();
