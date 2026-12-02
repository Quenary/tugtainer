import { readFileSync } from 'fs';
import Docker from 'dockerode';

const SOCKET_PATH = process.env.DOCKER_SOCKET ?? '/var/run/docker.sock';

let hubAuthLoaded = false;
let hubAuth: Docker.AuthConfig | undefined;

/** Docker Hub login from TUGTAINER_REGISTRY_CONFIG, for pulls only. */
function dockerHubAuth(): Docker.AuthConfig | undefined {
  if (hubAuthLoaded) {
    return hubAuth;
  }
  hubAuthLoaded = true;
  const dir = process.env.TUGTAINER_REGISTRY_CONFIG;
  if (!dir) {
    return undefined;
  }
  try {
    const data = JSON.parse(readFileSync(`${dir}/config.json`, 'utf8')) as {
      auths?: Record<string, { auth?: string }>;
    };
    const encoded = data.auths?.['https://index.docker.io/v1/']?.auth;
    if (!encoded) {
      return undefined;
    }
    const decoded = Buffer.from(encoded, 'base64').toString('utf8');
    const split = decoded.indexOf(':');
    if (split <= 0) {
      return undefined;
    }
    hubAuth = {
      username: decoded.slice(0, split),
      password: decoded.slice(split + 1),
      serveraddress: 'https://index.docker.io/v1/',
    };
    return hubAuth;
  } catch {
    return undefined;
  }
}

function isDockerHubImage(image: string): boolean {
  const slash = image.indexOf('/');
  if (slash === -1) {
    return true;
  }
  const host = image.slice(0, slash).toLowerCase();
  if (
    host === 'docker.io' ||
    host === 'index.docker.io' ||
    host === 'registry-1.docker.io'
  ) {
    return true;
  }
  return !host.includes('.') && !host.includes(':') && host !== 'localhost';
}

export function getDocker(): Docker {
  const host = process.env.DOCKER_HOST;
  if (host?.startsWith('tcp://') || host?.startsWith('http://')) {
    const url = new URL(host);
    return new Docker({
      protocol: 'http',
      host: url.hostname,
      port: url.port ? Number(url.port) : 2375,
    });
  }
  if (host?.startsWith('unix://')) {
    return new Docker({ socketPath: host.slice('unix://'.length) });
  }
  return new Docker({ socketPath: SOCKET_PATH });
}

export async function engineApiVersion(
  docker: Docker,
): Promise<[number, number]> {
  const version = await docker.version();
  const [major, minor] = version.ApiVersion.split('.').map((part) =>
    Number(part),
  );
  return [major || 0, minor || 0];
}

export function apiAtLeast(
  api: [number, number],
  major: number,
  minor: number,
): boolean {
  return api[0] > major || (api[0] === major && api[1] >= minor);
}

const BARE_IMAGE_ID = /^[0-9a-f]{64}$/i;

/**
 * Podman stores `docker.io/library/<name>` where Docker keeps the short name.
 * `docker.io/<name>` is the same image. Other registries stay unchanged.
 */
export function dockerHubRef(ref: string | null | undefined): string {
  let name = ref ?? '';
  if (name.startsWith('docker.io/')) {
    name = name.slice('docker.io/'.length);
  }
  if (name.startsWith('library/')) {
    name = name.slice('library/'.length);
  }
  return name;
}

/** Podman compat rejects a bare 64-hex id. `sha256:` is valid on both engines. */
export function imageApiRef(id: string): string {
  const bare = id.startsWith('sha256:') ? id.slice('sha256:'.length) : id;
  if (BARE_IMAGE_ID.test(bare)) {
    return `sha256:${bare}`;
  }
  return id;
}

export async function pullImage(docker: Docker, image: string): Promise<void> {
  const auth = isDockerHubImage(image) ? dockerHubAuth() : undefined;
  try {
    await new Promise<void>((resolve, reject) => {
      docker.pull(image, auth ? { authconfig: auth } : {}, (err, stream) => {
        if (err) {
          reject(err);
          return;
        }
        if (!stream) {
          reject(new Error(`Pull returned empty stream for ${image}`));
          return;
        }
        docker.modem.followProgress(stream, (followErr) => {
          if (followErr) {
            reject(followErr);
            return;
          }
          resolve();
        });
      });
    });
  } catch (err) {
    // Parallel pulls of the same public tag often fail on a registry handshake
    // while the image is already local. Keep that image; a missing one still fails.
    try {
      await docker.getImage(image).inspect();
    } catch {
      throw err;
    }
  }
}

export async function removeContainerIfExists(
  docker: Docker,
  name: string,
  options?: { removeVolumes?: boolean },
): Promise<void> {
  try {
    const container = docker.getContainer(name);
    await container.inspect();
    try {
      await container.stop({ t: 5 });
    } catch {
      // already stopped
    }
    await container.remove({ force: true, v: options?.removeVolumes ?? false });
  } catch (err) {
    const statusCode = (err as { statusCode?: number }).statusCode;
    if (statusCode !== 404) {
      throw err;
    }
  }
}

export async function removeImageTagIfExists(
  docker: Docker,
  image: string,
): Promise<void> {
  try {
    await docker.getImage(image).remove();
  } catch (err) {
    const statusCode = (err as { statusCode?: number }).statusCode;
    if (statusCode !== 404 && statusCode !== 409) {
      throw err;
    }
  }
}

export async function removeNetworkIfExists(
  docker: Docker,
  name: string,
): Promise<void> {
  try {
    const network = docker.getNetwork(name);
    await network.inspect();
    await network.remove();
  } catch (err) {
    const statusCode = (err as { statusCode?: number }).statusCode;
    if (statusCode !== 404) {
      throw err;
    }
  }
}

export async function removeVolumeIfExists(
  docker: Docker,
  name: string,
): Promise<void> {
  try {
    await docker.getVolume(name).remove();
  } catch (err) {
    const statusCode = (err as { statusCode?: number }).statusCode;
    if (statusCode !== 404) {
      throw err;
    }
  }
}

export async function connectContainerToNetwork(
  docker: Docker,
  networkName: string,
  containerName: string,
  options?: { aliases?: string[]; links?: string[]; ipv4Address?: string },
): Promise<void> {
  await docker.getNetwork(networkName).connect({
    Container: containerName,
    EndpointConfig: {
      Aliases: options?.aliases,
      Links: options?.links,
      IPAMConfig: options?.ipv4Address
        ? { IPv4Address: options.ipv4Address }
        : undefined,
    },
  });
}

export async function execInContainer(
  docker: Docker,
  name: string,
  cmd: string[],
): Promise<string> {
  const exec = await docker.getContainer(name).exec({
    Cmd: cmd,
    AttachStdout: true,
    AttachStderr: true,
    User: 'root',
  });
  const stream = await exec.start({ hijack: true, stdin: false });
  const chunks: Buffer[] = [];
  await new Promise<void>((resolve, reject) => {
    stream.on('data', (chunk: Buffer) => {
      chunks.push(Buffer.from(chunk));
    });
    stream.on('end', () => resolve());
    stream.on('error', reject);
  });
  return Buffer.concat(chunks).toString('utf8');
}
